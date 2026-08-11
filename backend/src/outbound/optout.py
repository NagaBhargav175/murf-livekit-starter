"""The do-not-call register.

Checked before every dial and written the instant someone asks to be left
alone. An alert nobody consented to receive is only defensible if "stop" works
the first time it is said, so this is deliberately the dumbest, most reliable
thing in the project: a JSON file, read fresh on every check, written whole.
"""

from __future__ import annotations

import json
import logging
import time

from outbound.outcomes import DATA_DIR, sip_user, write_json_atomic

logger = logging.getLogger("outbound.optout")

OPT_OUT_PATH = DATA_DIR / "opt_out.json"


def _normalise(destination: str) -> str:
    """Reduce a destination to something two spellings of it will share.

    Phone numbers compare by digits, so "+91 98765 43210" matches
    "+919876543210". SIP destinations have no digits to compare, so they fall
    back to their user part - matching "rakshak-demo" with
    "sip:rakshak-demo@sip.linphone.org".
    """
    user = sip_user(destination)
    digits = "".join(ch for ch in user if ch.isdigit())
    if digits:
        return digits
    return "".join(ch for ch in user.lower() if ch.isalnum())


def _load() -> list[dict]:
    if not OPT_OUT_PATH.exists():
        return []
    try:
        with OPT_OUT_PATH.open("r", encoding="utf-8") as handle:
            entries = json.load(handle)
    except (OSError, json.JSONDecodeError):
        logger.exception("opt-out register unreadable, treating as empty")
        return []
    return entries if isinstance(entries, list) else []


def is_opted_out(phone: str) -> bool:
    target = _normalise(phone)
    if not target:
        return False
    return any(_normalise(entry.get("phone", "")) == target for entry in _load())


def add(phone: str, reason: str = "", source: str = "call") -> bool:
    """Register a number. Returns False when it was already on the list."""
    if is_opted_out(phone):
        return False
    entries = _load()
    entries.append(
        {
            "phone": phone,
            "reason": reason,
            "source": source,
            "at": time.time(),
            "at_iso": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
    )
    write_json_atomic(OPT_OUT_PATH, entries)
    logger.info("added to do-not-call register: %s", reason or "no reason given")
    return True


def remove(phone: str) -> bool:
    """Take a number back off the register. Returns False when it was not on it."""
    target = _normalise(phone)
    entries = _load()
    kept = [e for e in entries if _normalise(e.get("phone", "")) != target]
    if len(kept) == len(entries):
        return False
    write_json_atomic(OPT_OUT_PATH, kept)
    return True


def all_entries() -> list[dict]:
    return _load()
