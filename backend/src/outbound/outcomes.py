"""What happened on the call, and whether to try again.

Inbound calls have one failure mode: nobody calls. Outbound has five, and each
one means something different. A busy signal means try again soon. A voicemail
means the message landed but nobody heard it live. A decline means a human
looked at the screen and said no, which is worth respecting even when the alert
is urgent.

The agent writes outcomes here and the dialer reads them back, which is also how
two separate processes agree on what happened without a database.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path

from outbound.alerts import Severity

logger = logging.getLogger("outbound.outcomes")

DATA_DIR = Path(
    os.getenv("RAKSHAK_DATA_DIR", Path(__file__).resolve().parents[2] / "data")
)
CALL_LOG_PATH = DATA_DIR / "call_log.jsonl"


class Outcome(str, Enum):
    """The five things that can happen to an outbound call, plus the good one."""

    COMPLETED = "completed"  # picked up, alert delivered, call ran its course
    OPTED_OUT = "opted_out"  # asked not to be called again - never dial again
    VOICEMAIL = "voicemail"  # a machine answered, message left
    ABANDONED = "abandoned"  # picked up then hung up before the alert landed
    NO_ANSWER = "no_answer"  # rang out
    BUSY = "busy"  # on another call
    DECLINED = "declined"  # actively rejected
    TRUNK_ERROR = "trunk_error"  # our side broke - auth, routing, provider 5xx
    FAILED = "failed"  # anything else, including a dead number

    @property
    def is_terminal(self) -> bool:
        """True when there is nothing to be gained by dialling again."""
        return self in (Outcome.COMPLETED, Outcome.OPTED_OUT)


# SIP response codes, as they come back from Twilio through LiveKit.
_SIP_CODE_TO_OUTCOME: dict[int, Outcome] = {
    404: Outcome.FAILED,  # number does not exist
    403: Outcome.FAILED,  # forbidden - usually an unverified number on a trial
    408: Outcome.NO_ANSWER,  # request timeout
    480: Outcome.NO_ANSWER,  # temporarily unavailable, phone off
    486: Outcome.BUSY,  # busy here
    487: Outcome.NO_ANSWER,  # request terminated, our ringing timeout fired
    600: Outcome.BUSY,  # busy everywhere
    603: Outcome.DECLINED,  # decline - a human pressed reject
    604: Outcome.FAILED,  # does not exist anywhere
    606: Outcome.FAILED,  # not acceptable
}


def classify_sip_status(status_code: int | str | None) -> Outcome:
    """Map a SIP response code onto an outcome we know how to act on."""
    if status_code is None:
        return Outcome.FAILED
    try:
        code = int(status_code)
    except (TypeError, ValueError):
        return Outcome.FAILED

    if code in _SIP_CODE_TO_OUTCOME:
        return _SIP_CODE_TO_OUTCOME[code]
    if 500 <= code < 600:
        return Outcome.TRUNK_ERROR  # provider or trunk problem, not the callee
    if code in (401, 407):
        return Outcome.TRUNK_ERROR  # our credentials are wrong
    return Outcome.FAILED


def outcome_from_twirp(err: Exception) -> tuple[Outcome, str, str]:
    """Pull the SIP status out of a LiveKit TwirpError.

    Returns the outcome, the raw status code as a string, and a human-readable
    status, because ``TwirpError.metadata`` is a plain string dict and both
    fields are worth keeping in the log.
    """
    metadata = getattr(err, "metadata", None) or {}
    code = metadata.get("sip_status_code", "")
    status = metadata.get("sip_status", "") or str(err)
    return classify_sip_status(code or None), str(code), status


@dataclass(frozen=True)
class RetryRule:
    """How many total attempts an outcome is worth, and how long to wait."""

    max_attempts: int  # including the first one
    delay_seconds: int
    note: str = ""


# Retry policy for warnings and advisories.
_BASE_RULES: dict[Outcome, RetryRule] = {
    Outcome.NO_ANSWER: RetryRule(3, 900, "phone may be away from them"),
    Outcome.BUSY: RetryRule(3, 300, "they are reachable, just mid-call"),
    Outcome.VOICEMAIL: RetryRule(2, 1800, "message is already there, try once live"),
    Outcome.ABANDONED: RetryRule(2, 600, "they hung up before the alert landed"),
    Outcome.DECLINED: RetryRule(1, 0, "a human said no"),
    Outcome.TRUNK_ERROR: RetryRule(3, 60, "our fault, not theirs"),
    Outcome.FAILED: RetryRule(1, 0, "bad number or unroutable"),
    Outcome.COMPLETED: RetryRule(1, 0, ""),
    Outcome.OPTED_OUT: RetryRule(1, 0, "never again"),
}

# Critical alerts push harder: more attempts, shorter gaps. A decline still gets
# exactly one more try, because an evacuation order is worth a second ring, and
# then it stops - a rejection is not consent to keep dialling.
_CRITICAL_RULES: dict[Outcome, RetryRule] = {
    Outcome.NO_ANSWER: RetryRule(5, 300, "keep trying, this one is life-safety"),
    Outcome.BUSY: RetryRule(5, 120, "they have the phone in their hand"),
    Outcome.VOICEMAIL: RetryRule(3, 600, "a machine heard it, they did not"),
    Outcome.ABANDONED: RetryRule(3, 300, "they may not have understood why"),
    Outcome.DECLINED: RetryRule(2, 600, "one more ring, then stop"),
    Outcome.TRUNK_ERROR: RetryRule(5, 30, "our fault, not theirs"),
}


def retry_rule(outcome: Outcome, severity: Severity) -> RetryRule:
    if severity is Severity.CRITICAL and outcome in _CRITICAL_RULES:
        return _CRITICAL_RULES[outcome]
    return _BASE_RULES.get(outcome, RetryRule(1, 0))


def should_retry(outcome: Outcome, severity: Severity, attempt: int) -> bool:
    """``attempt`` is the number of attempts already made, including this one."""
    if outcome.is_terminal:
        return False
    return attempt < retry_rule(outcome, severity).max_attempts


def sip_user(destination: str) -> str:
    """The user part of whatever we were asked to dial.

    Twilio takes E.164 numbers, Linphone takes SIP usernames, and either can
    arrive as a bare string or a full `sip:user@host` address.
    """
    return destination.strip().removeprefix("sip:").split("@", 1)[0]


def destination_slug(destination: str) -> str:
    """A short token safe to use in a room name or participant identity.

    Numbers collapse to their last ten digits; SIP usernames keep their letters.
    Assuming digits here is what breaks the Linphone path, where the destination
    has none at all.
    """
    user = sip_user(destination)
    digits = "".join(ch for ch in user if ch.isdigit())
    if digits:
        return digits[-10:]
    slug = "".join(ch if ch.isalnum() else "-" for ch in user).strip("-").lower()
    return slug[:32] or "caller"


def mask_phone(destination: str) -> str:
    """Hide the middle of a number for console output and screen recordings."""
    value = destination.strip()
    if len(value) <= 6:
        return value
    return f"{value[:3]}{'*' * (len(value) - 6)}{value[-3:]}"


@dataclass
class CallRecord:
    """One attempt, start to finish."""

    call_id: str
    room: str
    phone: str
    alert: str
    severity: str
    attempt: int
    outcome: str
    sip_status_code: str = ""
    sip_status: str = ""
    answered: bool = False
    alert_delivered: bool = False
    duration_seconds: float = 0.0
    name: str = ""
    district: str = ""
    village: str = ""
    welfare: dict = field(default_factory=dict)
    notes: str = ""
    at: float = 0.0

    def to_json(self) -> str:
        payload = asdict(self)
        payload["at"] = self.at or time.time()
        payload["at_iso"] = time.strftime(
            "%Y-%m-%dT%H:%M:%S", time.localtime(payload["at"])
        )
        return json.dumps(payload, ensure_ascii=False)


def append_record(record: CallRecord) -> None:
    """Append one line to the call log, creating the log if it is missing.

    Line-buffered JSONL rather than a database on purpose: the agent process and
    the dialer process both touch this file, and an append of a single line
    under a few kilobytes is atomic enough on both Windows and POSIX for a
    single-district campaign.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with CALL_LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(record.to_json() + "\n")
    except OSError:
        logger.exception("could not write call record for %s", record.room)


def read_records() -> list[dict]:
    """Every record written so far, oldest first."""
    if not CALL_LOG_PATH.exists():
        return []
    records: list[dict] = []
    with CALL_LOG_PATH.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                logger.warning("skipping malformed call log line")
    return records


def find_record(call_id: str) -> dict | None:
    """The record for one attempt, if the agent has written it yet."""
    for record in reversed(read_records()):
        if record.get("call_id") == call_id:
            return record
    return None


def write_json_atomic(path: Path, payload: object) -> None:
    """Replace a JSON file in one step so a crash cannot truncate it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except OSError:
        Path(tmp_name).unlink(missing_ok=True)
        raise
