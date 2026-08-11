"""Register the SIP trunk Rakshak places calls through.

LiveKit needs to know where to hand a call off to reach the phone network. That
is an outbound trunk, and it points at either a Twilio Elastic SIP Trunk or, if
the Twilio trial is spent, a free Linphone SIP account.

    uv run python scripts/setup_outbound_trunk.py          # create it
    uv run python scripts/setup_outbound_trunk.py --save   # and write the ID to .env.local
    uv run python scripts/setup_outbound_trunk.py --list
    uv run python scripts/setup_outbound_trunk.py --delete ST_xxxxxxxx
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from livekit import api
from livekit.protocol.sip import (
    CreateSIPOutboundTrunkRequest,
    DeleteSIPTrunkRequest,
    ListSIPOutboundTrunkRequest,
    SIPMediaEncryption,
    SIPOutboundTrunkInfo,
    SIPTransport,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BACKEND_DIR / ".env.local"
ENV_KEY = "SIP_OUTBOUND_TRUNK_ID"

load_dotenv(ENV_PATH)


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        sys.exit(
            f"{name} is not set in {ENV_PATH.name}. See the Day 6 setup in the README."
        )
    return value


def build_twilio_trunk() -> SIPOutboundTrunkInfo:
    """A Twilio Elastic SIP Trunk, addressed by its Termination SIP URI.

    The username and password are the Twilio *credential list* attached to the
    trunk's Termination tab, not your Twilio account SID and auth token.
    """
    address = _require("TWILIO_SIP_TERMINATION_URI")
    # Twilio shows the URI as sip:name.pstn.twilio.com; LiveKit wants the host.
    address = address.removeprefix("sip:").removesuffix(";transport=tcp").strip("/")

    number = _require("TWILIO_PHONE_NUMBER")
    return SIPOutboundTrunkInfo(
        name="Rakshak outbound (Twilio)",
        address=address,
        numbers=[number],
        auth_username=_require("TWILIO_SIP_USERNAME"),
        auth_password=_require("TWILIO_SIP_PASSWORD"),
        transport=SIPTransport.SIP_TRANSPORT_AUTO,
    )


def build_linphone_trunk() -> SIPOutboundTrunkInfo:
    """A free Linphone SIP account, for when the Twilio trial runs out.

    Calls go to a Linphone address rather than a real phone number, so dial the
    username (e.g. `rakshak-demo`) instead of +91...
    """
    username = _require("LINPHONE_USERNAME")
    return SIPOutboundTrunkInfo(
        name="Rakshak outbound (Linphone)",
        address=os.getenv("LINPHONE_SIP_DOMAIN", "sip.linphone.org").strip(),
        numbers=[username],
        auth_username=username,
        auth_password=_require("LINPHONE_PASSWORD"),
        # Linphone's servers expect TLS; SIP_TRANSPORT_AUTO negotiates to UDP
        # and the registration is rejected.
        transport=SIPTransport.SIP_TRANSPORT_TLS,
        # The Linphone app ships with encrypted media mandatory, so a trunk
        # offering plain RTP gets a 488 Not Acceptable Here and the phone never
        # rings. ALLOW negotiates SRTP when the callee wants it and stays
        # compatible with devices that do not.
        media_encryption=SIPMediaEncryption.SIP_MEDIA_ENCRYPT_ALLOW,
    )


def save_to_env(trunk_id: str) -> None:
    """Set SIP_OUTBOUND_TRUNK_ID in .env.local, replacing any existing value."""
    lines = (
        ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    )
    replaced = False
    for i, line in enumerate(lines):
        if line.startswith(f"{ENV_KEY}="):
            lines[i] = f"{ENV_KEY}={trunk_id}"
            replaced = True
            break
    if not replaced:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"{ENV_KEY}={trunk_id}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  wrote {ENV_KEY} to {ENV_PATH.name}")


async def create(provider: str, save: bool) -> None:
    trunk = build_twilio_trunk() if provider == "twilio" else build_linphone_trunk()

    async with api.LiveKitAPI() as lkapi:
        existing = await lkapi.sip.list_outbound_trunk(ListSIPOutboundTrunkRequest())
        for item in existing.items:
            if item.name == trunk.name and item.address == trunk.address:
                print(f"A matching trunk already exists: {item.sip_trunk_id}")
                if save:
                    save_to_env(item.sip_trunk_id)
                return

        created = await lkapi.sip.create_outbound_trunk(
            CreateSIPOutboundTrunkRequest(trunk=trunk)
        )

    print(f"Created outbound trunk via {provider}")
    print(f"  address:  {trunk.address}")
    print(f"  numbers:  {', '.join(trunk.numbers)}")
    print(f"  trunk ID: {created.sip_trunk_id}")
    if save:
        save_to_env(created.sip_trunk_id)
    else:
        print(f"\nAdd this to {ENV_PATH.name}:\n  {ENV_KEY}={created.sip_trunk_id}")


async def show_list() -> None:
    async with api.LiveKitAPI() as lkapi:
        trunks = await lkapi.sip.list_outbound_trunk(ListSIPOutboundTrunkRequest())
    if not trunks.items:
        print("No outbound trunks on this LiveKit project yet.")
        return
    for item in trunks.items:
        numbers = ", ".join(item.numbers) or "-"
        print(f"{item.sip_trunk_id}  {item.name}  {item.address}  [{numbers}]")


async def delete(trunk_id: str) -> None:
    async with api.LiveKitAPI() as lkapi:
        await lkapi.sip.delete_trunk(DeleteSIPTrunkRequest(sip_trunk_id=trunk_id))
    print(f"Deleted {trunk_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--provider",
        choices=("twilio", "linphone"),
        default=os.getenv("SIP_PROVIDER", "twilio"),
        help="where the call leaves LiveKit (default: $SIP_PROVIDER or twilio)",
    )
    parser.add_argument(
        "--save", action="store_true", help="write the trunk ID to .env.local"
    )
    parser.add_argument(
        "--list", action="store_true", help="show existing outbound trunks"
    )
    parser.add_argument("--delete", metavar="TRUNK_ID", help="delete an outbound trunk")
    args = parser.parse_args()

    for key in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        _require(key)

    if args.list:
        asyncio.run(show_list())
    elif args.delete:
        asyncio.run(delete(args.delete))
    else:
        asyncio.run(create(args.provider, args.save))


if __name__ == "__main__":
    main()
