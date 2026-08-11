"""Place the calls.

The agent worker does not dial anyone on its own. This is the thing that
decides a household should be rung, checks the do-not-call register, hands the
job to LiveKit, waits to hear how it went, and decides whether to try again.

    python scripts/call.py --to +919876543210 --alert flood --district Darbhanga
    python scripts/call.py --csv households.csv --alert cyclone
    python scripts/call.py --report
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
import os
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from livekit import api

from outbound import optout
from outbound.alerts import ALERTS, DialRequest, Recipient, get_alert
from outbound.outcomes import (
    CALL_LOG_PATH,
    Outcome,
    destination_slug,
    find_record,
    mask_phone,
    read_records,
    retry_rule,
    should_retry,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env.local")

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("dialer")

AGENT_NAME = os.getenv("AGENT_NAME", "rakshak")
POLL_INTERVAL = 2.0


def _call_timeout() -> float:
    """Long enough for the phone to ring out and the call to run its course."""
    ringing = int(os.getenv("OUTBOUND_RINGING_TIMEOUT", "40"))
    max_call = int(os.getenv("OUTBOUND_MAX_CALL_SECONDS", "300"))
    return ringing + max_call + 45


async def wait_for_outcome(call_id: str, timeout: float) -> dict | None:
    """Wait for the agent to write this attempt's record to the call log.

    Two processes, one file. The agent is the only thing that knows how a call
    actually ended, so the dialer reads its verdict rather than guessing from
    room state.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        record = find_record(call_id)
        if record:
            return record
        await asyncio.sleep(POLL_INTERVAL)
    return None


async def dial_once(
    lkapi: api.LiveKitAPI,
    dial: DialRequest,
    attempt: int,
) -> dict | None:
    """Dispatch one attempt and return the record the agent wrote for it."""
    dial.recipient.attempt = attempt
    dial.call_id = uuid.uuid4().hex
    tail = destination_slug(dial.phone_number)[-6:]
    room = f"rakshak-out-{dial.alert_key}-{tail}-{dial.call_id[:6]}"

    try:
        await lkapi.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(
                agent_name=AGENT_NAME,
                room=room,
                metadata=json.dumps(dial.to_dict(), ensure_ascii=False),
            )
        )
    except api.TwirpError as err:
        print(f"    could not dispatch the agent: {err.message}")
        print(
            f"    is the worker running? `uv run python src/agent.py dev` (agent_name={AGENT_NAME})"
        )
        return None

    print(f"    dispatched to room {room}, ringing...")
    record = await wait_for_outcome(dial.call_id, _call_timeout())
    if record is None:
        print("    no outcome recorded - the worker may have died mid-call")
    return record


async def call_household(
    lkapi: api.LiveKitAPI,
    dial: DialRequest,
    max_attempts: int | None,
    retry_delay: int | None,
    dry_run: bool,
) -> str:
    """Ring one household, retrying according to the policy for this alert."""
    alert = dial.alert
    recipient = dial.recipient
    label = recipient.name or mask_phone(dial.phone_number)
    print(
        f"\n{label}  [{mask_phone(dial.phone_number)}]  {alert.hazard_en}, {alert.severity.value}"
    )

    if optout.is_opted_out(dial.phone_number):
        print("    on the do-not-call register - skipping")
        return "skipped_opted_out"

    if dry_run:
        print(f"    dry run, would dial {mask_phone(dial.phone_number)}")
        return "dry_run"

    attempt = 1
    while True:
        print(f"    attempt {attempt}")
        record = await dial_once(lkapi, dial, attempt)
        if record is None:
            return "no_record"

        outcome = Outcome(record.get("outcome", Outcome.FAILED.value))
        detail = record.get("sip_status") or record.get("notes") or ""
        print(f"    -> {outcome.value}{f'  ({detail})' if detail else ''}")

        if record.get("welfare"):
            print(f"    welfare: {json.dumps(record['welfare'], ensure_ascii=False)}")

        rule = retry_rule(outcome, alert.severity)
        if max_attempts is None:
            retry = should_retry(outcome, alert.severity, attempt)
        else:
            # An explicit ceiling overrides the policy, but never the two
            # outcomes that mean "stop": completed, and asked not to be called.
            retry = not outcome.is_terminal and attempt < max_attempts

        if not retry:
            if not outcome.is_terminal:
                print(f"    giving up after {attempt} attempt(s)")
            return outcome.value

        delay = retry_delay if retry_delay is not None else rule.delay_seconds
        note = f" - {rule.note}" if rule.note else ""
        print(f"    retrying in {delay}s{note}")
        await asyncio.sleep(delay)
        attempt += 1


def load_csv(path: Path) -> list[Recipient]:
    """Read a household register. Only `phone` is required."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    recipients = []
    for row in rows:
        cleaned = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        if not cleaned.get("phone"):
            continue
        recipients.append(Recipient.from_dict(cleaned))
    return recipients


async def run_campaign(args: argparse.Namespace) -> int:
    alert = get_alert(args.alert)
    trunk_id = args.trunk_id or os.getenv("SIP_OUTBOUND_TRUNK_ID", "")
    if not trunk_id and not args.dry_run:
        print(
            "SIP_OUTBOUND_TRUNK_ID is not set. Run scripts/setup_outbound_trunk.py first."
        )
        return 1

    if args.csv:
        recipients = load_csv(Path(args.csv))
        if not recipients:
            print(f"No rows with a phone number in {args.csv}")
            return 1
    else:
        recipients = [
            Recipient(
                phone=args.to,
                name=args.name,
                district=args.district,
                village=args.village,
                language=args.language,
                notes=args.notes,
            )
        ]

    for recipient in recipients:
        recipient.district = recipient.district or args.district
        recipient.village = recipient.village or args.village

    window = args.window or alert.default_window_hi
    print(
        f"{alert.hazard_en} alert ({alert.severity.value}) for "
        f"{len(recipients)} household(s), via trunk {trunk_id or '-'}"
    )

    results: Counter[str] = Counter()
    async with api.LiveKitAPI() as lkapi:
        for recipient in recipients:
            dial = DialRequest(
                phone_number=recipient.phone,
                alert_key=alert.key,
                recipient=recipient,
                trunk_id=trunk_id,
                window_hi=window,
            )
            try:
                results[
                    await call_household(
                        lkapi, dial, args.max_attempts, args.retry_delay, args.dry_run
                    )
                ] += 1
            except KeyboardInterrupt:
                print("\nstopped")
                break

    print("\nCampaign summary")
    for outcome, count in results.most_common():
        print(f"  {outcome:<20} {count}")
    print(f"\nFull log: {CALL_LOG_PATH}")
    return 0


def show_report() -> int:
    records = read_records()
    if not records:
        print(f"No calls logged yet ({CALL_LOG_PATH} is empty or missing).")
        return 0

    print(f"{len(records)} attempt(s) logged\n")
    print(f"{'when':<20}{'who':<18}{'alert':<14}{'try':<5}{'outcome':<14}{'sec':>6}")
    print("-" * 77)
    for record in records:
        who = record.get("name") or mask_phone(record.get("phone", ""))
        print(
            f"{record.get('at_iso', ''):<20}"
            f"{who[:17]:<18}"
            f"{record.get('alert', ''):<14}"
            f"{record.get('attempt', ''):<5}"
            f"{record.get('outcome', ''):<14}"
            f"{record.get('duration_seconds', 0):>6}"
        )

    totals = Counter(r.get("outcome", "?") for r in records)
    delivered = sum(1 for r in records if r.get("alert_delivered"))
    print("\nOutcomes")
    for outcome, count in totals.most_common():
        print(f"  {outcome:<16} {count}")
    print(f"\nAlerts actually delivered: {delivered}/{len(records)}")

    entries = optout.all_entries()
    if entries:
        print(f"\nDo-not-call register: {len(entries)} number(s)")
        for entry in entries:
            print(f"  {mask_phone(entry.get('phone', ''))}  {entry.get('reason', '')}")
    return 0


def show_alerts() -> int:
    print(f"{'key':<24}{'severity':<11}hazard")
    print("-" * 60)
    for key, alert in ALERTS.items():
        print(
            f"{key:<24}{alert.severity.value:<11}{alert.hazard_en} / {alert.hazard_hi}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="call.py",
        description="Place Rakshak's outbound disaster alert calls.",
    )
    parser.add_argument("--to", help="number to call, in E.164 (+919876543210)")
    parser.add_argument("--csv", help="household register with a `phone` column")
    parser.add_argument(
        "--alert", default="flood", help="alert key (see --list-alerts)"
    )
    parser.add_argument("--name", default="", help="who answers, for the greeting")
    parser.add_argument("--district", default="", help="district the alert covers")
    parser.add_argument("--village", default="", help="village or area")
    parser.add_argument("--language", default="hi")
    parser.add_argument("--notes", default="", help="what the register knows already")
    parser.add_argument("--window", default="", help="override the Hindi time window")
    parser.add_argument("--trunk-id", default="", help="override SIP_OUTBOUND_TRUNK_ID")
    parser.add_argument(
        "--max-attempts",
        type=int,
        help="override the retry policy's attempt ceiling",
    )
    parser.add_argument(
        "--retry-delay",
        type=int,
        help="override the wait between attempts, in seconds",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="resolve everything but do not dial"
    )
    parser.add_argument(
        "--report", action="store_true", help="summarise the call log and exit"
    )
    parser.add_argument(
        "--list-alerts", action="store_true", help="show the alert catalogue"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        # Windows consoles default to cp1252, which cannot encode Devanagari.
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = build_parser().parse_args(argv)

    if args.list_alerts:
        return show_alerts()
    if args.report:
        return show_report()
    if not args.to and not args.csv:
        build_parser().print_help()
        print("\nGive it someone to call: --to +919876543210, or --csv households.csv")
        return 1

    try:
        return asyncio.run(run_campaign(args))
    except KeyboardInterrupt:
        print("\nstopped")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
