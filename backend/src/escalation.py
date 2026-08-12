"""Human Escalation Management for Rakshak Voice AI Agent.

Tracks, stores, sanitizes, and dispatches human help requests to SQLite database
and external Webhooks (e.g., Discord).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
import sqlite3
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("agent.escalation")

_DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "rakshak.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS escalation_requests (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    reference_id        TEXT UNIQUE NOT NULL,
    user_id             TEXT NOT NULL,
    caller_name         TEXT,
    caller_location     TEXT,
    contact_number      TEXT,
    reason              TEXT NOT NULL,
    summary             TEXT NOT NULL,
    checked_actions     TEXT,
    urgency             TEXT NOT NULL DEFAULT 'medium',
    status              TEXT NOT NULL DEFAULT 'open',
    language            TEXT NOT NULL DEFAULT 'Hindi',
    preferred_followup  TEXT NOT NULL DEFAULT 'Phone Call',
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);
"""

# Regex patterns for removing sensitive private information
_SENSITIVE_PATTERNS = [
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "[AADHAAR REDACTED]"),
    (
        re.compile(r"\b(otp|pin|password|passwd|cvv)\s*[:=]?\s*\d+\b", re.IGNORECASE),
        "[SENSITIVE TOKEN REDACTED]",
    ),
    (re.compile(r"\b\d{9,18}\b"), "[ACCOUNT/CARD REDACTED]"),
]


def sanitize_private_info(text: str) -> str:
    """Scrub sensitive private details like Aadhaar, OTPs, PINs, bank accounts."""
    if not text:
        return ""
    sanitized = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _generate_ref_id() -> str:
    digits = "".join(random.choices("0123456789ABCDEF", k=5))
    return f"ESC-{digits}"


@dataclass
class EscalationRecord:
    id: int
    reference_id: str
    user_id: str
    caller_name: str | None
    caller_location: str | None
    contact_number: str | None
    reason: str
    summary: str
    checked_actions: str | None
    urgency: str
    status: str
    language: str
    preferred_followup: str
    created_at: str
    updated_at: str

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "reference_id": self.reference_id,
            "user_id": self.user_id,
            "caller_name": self.caller_name,
            "caller_location": self.caller_location,
            "contact_number": self.contact_number,
            "reason": self.reason,
            "summary": self.summary,
            "checked_actions": self.checked_actions,
            "urgency": self.urgency,
            "status": self.status,
            "language": self.language,
            "preferred_followup": self.preferred_followup,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class EscalationStore:
    """SQLite-backed store for human escalation requests."""

    def __init__(self, db_path: str | os.PathLike[str] | None = None) -> None:
        self._path = Path(db_path or os.getenv("RAKSHAK_DB_PATH") or _DEFAULT_DB)
        if str(self._path) != ":memory:":
            self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_lock = asyncio.Lock()
        self._ready = False

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _create_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)

    async def ensure_schema(self) -> None:
        if self._ready:
            return
        async with self._init_lock:
            if self._ready:
                return
            await asyncio.to_thread(self._create_schema)
            self._ready = True
            logger.info("escalation store ready at %s", self._path)

    def _find_active_escalation_sync(self, user_id: str) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute(
                """
                SELECT * FROM escalation_requests
                WHERE user_id = ? AND status IN ('open', 'in_progress')
                ORDER BY updated_at DESC LIMIT 1
                """,
                (user_id,),
            ).fetchone()

    def _create_or_update_sync(
        self,
        user_id: str,
        caller_name: str | None,
        caller_location: str | None,
        contact_number: str | None,
        reason: str,
        summary: str,
        checked_actions: str | None,
        urgency: str,
        language: str,
        preferred_followup: str,
    ) -> EscalationRecord:
        clean_reason = sanitize_private_info(reason)
        clean_summary = sanitize_private_info(summary)
        clean_actions = sanitize_private_info(checked_actions or "")
        clean_urgency = (
            urgency.lower()
            if urgency.lower() in ("low", "medium", "high", "emergency")
            else "high"
        )

        now = _now_iso()
        existing = self._find_active_escalation_sync(user_id)

        with self._connect() as conn:
            if existing:
                # Update existing request to avoid duplicates
                ref_id = existing["reference_id"]
                updated_summary = (
                    f"{existing['summary']}\n[Update {now}]: {clean_summary}"
                )
                conn.execute(
                    """
                    UPDATE escalation_requests
                    SET caller_name = COALESCE(?, caller_name),
                        caller_location = COALESCE(?, caller_location),
                        contact_number = COALESCE(?, contact_number),
                        reason = ?,
                        summary = ?,
                        checked_actions = ?,
                        urgency = ?,
                        updated_at = ?
                    WHERE reference_id = ?
                    """,
                    (
                        caller_name,
                        caller_location,
                        contact_number,
                        clean_reason,
                        updated_summary,
                        clean_actions,
                        clean_urgency,
                        now,
                        ref_id,
                    ),
                )
                logger.info(
                    "Updated existing escalation ticket %s for user %s", ref_id, user_id
                )
            else:
                # Create brand new escalation request
                ref_id = _generate_ref_id()
                conn.execute(
                    """
                    INSERT INTO escalation_requests (
                        reference_id, user_id, caller_name, caller_location, contact_number,
                        reason, summary, checked_actions, urgency, status, language,
                        preferred_followup, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?)
                    """,
                    (
                        ref_id,
                        user_id,
                        caller_name,
                        caller_location,
                        contact_number,
                        clean_reason,
                        clean_summary,
                        clean_actions,
                        clean_urgency,
                        language,
                        preferred_followup,
                        now,
                        now,
                    ),
                )
                logger.info(
                    "Created new escalation ticket %s for user %s", ref_id, user_id
                )

            row = conn.execute(
                "SELECT * FROM escalation_requests WHERE reference_id = ?", (ref_id,)
            ).fetchone()

        return EscalationRecord(
            id=row["id"],
            reference_id=row["reference_id"],
            user_id=row["user_id"],
            caller_name=row["caller_name"],
            caller_location=row["caller_location"],
            contact_number=row["contact_number"],
            reason=row["reason"],
            summary=row["summary"],
            checked_actions=row["checked_actions"],
            urgency=row["urgency"],
            status=row["status"],
            language=row["language"],
            preferred_followup=row["preferred_followup"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def create_or_update(
        self,
        user_id: str,
        caller_name: str | None,
        caller_location: str | None,
        contact_number: str | None,
        reason: str,
        summary: str,
        checked_actions: str | None = None,
        urgency: str = "high",
        language: str = "Hindi",
        preferred_followup: str = "Phone Call",
    ) -> EscalationRecord:
        await self.ensure_schema()
        record = await asyncio.to_thread(
            self._create_or_update_sync,
            user_id,
            caller_name,
            caller_location,
            contact_number,
            reason,
            summary,
            checked_actions,
            urgency,
            language,
            preferred_followup,
        )
        # Dispatch webhook asynchronously if configured
        task = asyncio.create_task(self._dispatch_webhook(record))
        task.add_done_callback(lambda t: None)
        return record

    async def _dispatch_webhook(self, record: EscalationRecord) -> None:
        webhook_url = os.getenv("DISCORD_WEBHOOK_URL") or os.getenv(
            "ESCALATION_WEBHOOK_URL"
        )
        if not webhook_url:
            return

        def _send_sync():
            try:
                payload = {
                    "embeds": [
                        {
                            "title": f"🚨 HUMAN ESCALATION REQUEST [{record.urgency.upper()}] - {record.reference_id}",
                            "color": 0xFF0000
                            if record.urgency == "emergency"
                            else 0xFFA500,
                            "fields": [
                                {
                                    "name": "Caller Name",
                                    "value": record.caller_name or "Unknown",
                                    "inline": True,
                                },
                                {
                                    "name": "Location",
                                    "value": record.caller_location or "Not specified",
                                    "inline": True,
                                },
                                {
                                    "name": "Follow-up",
                                    "value": f"{record.preferred_followup} ({record.contact_number or 'On line'})",
                                    "inline": True,
                                },
                                {
                                    "name": "Reason",
                                    "value": record.reason,
                                    "inline": False,
                                },
                                {
                                    "name": "Situation Summary",
                                    "value": record.summary,
                                    "inline": False,
                                },
                                {
                                    "name": "Checked Actions",
                                    "value": record.checked_actions
                                    or "Initial safety guidance given",
                                    "inline": False,
                                },
                            ],
                            "footer": {
                                "text": f"Rakshak AI Helpline • Reference: {record.reference_id}"
                            },
                            "timestamp": record.created_at,
                        }
                    ]
                }
                req = urllib.request.Request(
                    webhook_url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "RakshakEscalation/1.0",
                    },
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    logger.info(
                        "Webhook dispatched for %s (status %s)",
                        record.reference_id,
                        resp.status,
                    )
            except Exception as e:
                logger.warning(
                    "Failed to dispatch escalation webhook for %s: %s",
                    record.reference_id,
                    e,
                )

        await asyncio.to_thread(_send_sync)

    def _get_escalations_sync(
        self, status: str | None = None, limit: int = 50
    ) -> list[dict]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM escalation_requests WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM escalation_requests ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()

        return [dict(row) for row in rows]

    async def get_escalations(
        self, status: str | None = None, limit: int = 50
    ) -> list[dict]:
        await self.ensure_schema()
        return await asyncio.to_thread(self._get_escalations_sync, status, limit)

    def _update_status_sync(self, reference_id: str, new_status: str) -> bool:
        now = _now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE escalation_requests SET status = ?, updated_at = ? WHERE reference_id = ?",
                (new_status, now, reference_id),
            )
            return cursor.rowcount > 0

    async def update_status(self, reference_id: str, new_status: str) -> bool:
        await self.ensure_schema()
        return await asyncio.to_thread(
            self._update_status_sync, reference_id, new_status
        )
