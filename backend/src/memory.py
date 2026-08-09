"""Caller memory for Rakshak — a small SQLite store, one row per caller.

Track: Disaster Response. A second call from the same household should not start
from zero. Where they are, how many of them there are, and who among them cannot
walk out on their own are the things worth carrying across calls — asking again
while the water is rising wastes the only minutes that matter.

Two rules are enforced here rather than in the prompt, because a prompt is a
request and this is a promise:

1. Nothing is written without consent. :meth:`CallerMemory.save` refuses a write
   that is not marked consented, and once a caller declines, the latch on the
   session keeps refusing for the rest of the call.
2. Only the four known facts are stored. A free-text note from an LLM is exactly
   where a medical detail nobody agreed to keep would end up, so unknown keys are
   dropped on the way in.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("agent.memory")

# The facts worth carrying between calls on this track. Anything else the model
# tries to save is discarded — see _clean_facts.
ALLOWED_FACTS = (
    "location",  # village or area, district, nearest landmark
    "household_size",  # how many people are with them
    "mobility_needs",  # elderly, disabled, injured, pregnant — who cannot move alone
    "last_check_in",  # what the previous call was about, in one short line
)

_DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "rakshak.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS callers (
    user_id             TEXT PRIMARY KEY,
    name                TEXT,
    language_preference TEXT NOT NULL DEFAULT 'hi',
    facts               TEXT NOT NULL DEFAULT '{}',
    last_interaction    TEXT NOT NULL
);
"""


@dataclass
class CallerRecord:
    """One caller, as stored."""

    user_id: str
    name: str | None = None
    language_preference: str = "hi"
    facts: dict[str, str] = field(default_factory=dict)
    last_interaction: str = ""

    def as_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "name": self.name,
            "language_preference": self.language_preference,
            "facts": self.facts,
            "last_interaction": self.last_interaction,
        }

    def summary_for_agent(self) -> str:
        """What the agent is told when it looks this caller up.

        Plain sentences rather than JSON: the model reads this straight into a
        spoken greeting, and it should not be tempted to read a brace out loud.
        """
        known = [f"Name: {self.name}"] if self.name else []
        labels = {
            "location": "Location",
            "household_size": "People in the household",
            "mobility_needs": "Who cannot move without help",
            "last_check_in": "Last call was about",
        }
        known += [
            f"{labels[key]}: {self.facts[key]}"
            for key in ALLOWED_FACTS
            if self.facts.get(key)
        ]
        if not known:
            return "This caller has a record but nothing useful saved in it yet."
        return (
            "You have spoken to this caller before. Here is what they agreed to "
            "let you keep:\n"
            + "\n".join(known)
            + f"\nLast call: {self.last_interaction}"
        )


def _clean_facts(facts: dict[str, str | int | None] | None) -> dict[str, str]:
    """Keep the four known facts, drop everything else, trim what is left.

    Values are capped because the record is a memo, not a transcript, and a long
    one costs context on every later call.
    """
    if not facts:
        return {}

    cleaned: dict[str, str] = {}
    for key, value in facts.items():
        if key not in ALLOWED_FACTS:
            logger.warning("dropping unknown fact key %r", key)
            continue
        if value is None:
            continue
        text = str(value).strip()
        if text:
            cleaned[key] = text[:200]
    return cleaned


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ConsentError(RuntimeError):
    """Raised when a write is attempted without the caller having agreed."""


class CallerMemory:
    """SQLite-backed caller store.

    Every call opens its own connection inside a worker thread. sqlite3 objects
    are not safe to share across threads, and the alternative — holding one
    connection and blocking the event loop on it — would stall the audio pipeline
    for the length of the query.
    """

    def __init__(self, db_path: str | os.PathLike[str] | None = None) -> None:
        self._path = Path(db_path or os.getenv("RAKSHAK_DB_PATH") or _DEFAULT_DB)
        if str(self._path) != ":memory:":
            self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_lock = asyncio.Lock()
        self._ready = False

    @property
    def path(self) -> Path:
        return self._path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _create_schema(self) -> None:
        with self._connect() as conn:
            # WAL lets a read run while the previous call's write is still
            # settling, which is the whole point of prefetching the lookup.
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
            logger.info("caller memory ready at %s", self._path)

    # ------------------------------------------------------------------ reads

    def _get_sync(self, user_id: str) -> CallerRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM callers WHERE user_id = ?", (user_id,)
            ).fetchone()
        if row is None:
            return None
        try:
            facts = json.loads(row["facts"])
        except (json.JSONDecodeError, TypeError):
            logger.warning("unreadable facts for %s, treating as empty", user_id)
            facts = {}
        return CallerRecord(
            user_id=row["user_id"],
            name=row["name"],
            language_preference=row["language_preference"],
            facts=facts if isinstance(facts, dict) else {},
            last_interaction=row["last_interaction"],
        )

    async def get(self, user_id: str) -> CallerRecord | None:
        """Return the stored record, or None for a caller we have not met."""
        await self.ensure_schema()
        return await asyncio.to_thread(self._get_sync, user_id)

    # ----------------------------------------------------------------- writes

    def _save_sync(
        self,
        user_id: str,
        name: str | None,
        facts: dict[str, str],
        language_preference: str,
    ) -> CallerRecord:
        existing = self._get_sync(user_id)

        # Merge rather than replace: a second call that only mentions mobility
        # needs must not wipe the location the first call established.
        merged = dict(existing.facts) if existing else {}
        merged.update(facts)
        record = CallerRecord(
            user_id=user_id,
            name=name or (existing.name if existing else None),
            language_preference=language_preference,
            facts=merged,
            last_interaction=_now(),
        )

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO callers
                    (user_id, name, language_preference, facts, last_interaction)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    name                = excluded.name,
                    language_preference = excluded.language_preference,
                    facts               = excluded.facts,
                    last_interaction    = excluded.last_interaction
                """,
                (
                    record.user_id,
                    record.name,
                    record.language_preference,
                    json.dumps(record.facts, ensure_ascii=False),
                    record.last_interaction,
                ),
            )
        return record

    async def save(
        self,
        user_id: str,
        *,
        consent: bool,
        name: str | None = None,
        facts: dict[str, str | int | None] | None = None,
        language_preference: str = "hi",
    ) -> CallerRecord:
        """Write what the caller agreed to keep.

        ``consent`` is not a formality. Without it this raises and nothing
        touches the database, so a model that forgets to ask cannot write by
        accident.
        """
        if not consent:
            raise ConsentError("caller has not agreed to be remembered")

        await self.ensure_schema()
        return await asyncio.to_thread(
            self._save_sync, user_id, name, _clean_facts(facts), language_preference
        )

    def _forget_sync(self, user_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM callers WHERE user_id = ?", (user_id,))
            return cursor.rowcount > 0

    async def forget(self, user_id: str) -> bool:
        """Delete the caller's record. True if there was one to delete."""
        await self.ensure_schema()
        deleted = await asyncio.to_thread(self._forget_sync, user_id)
        logger.info("forget %s: %s", user_id, "deleted" if deleted else "nothing found")
        return deleted


class SessionMemory:
    """One call's view of the store: the caller it belongs to, and their consent.

    The prefetch starts before the greeting is generated, so by the time the
    agent actually asks who this is, the answer is already in hand and the caller
    hears no gap.

    ``opted_out`` is a latch. Once the caller says no, it stays no for the rest
    of the call whatever the model does next — a refusal the caller has to repeat
    is not a refusal that was heard.
    """

    def __init__(self, store: CallerMemory, user_id: str) -> None:
        self._store = store
        self._user_id = user_id
        self._prefetch: asyncio.Task[CallerRecord | None] | None = None
        self.opted_out = False

    @property
    def user_id(self) -> str:
        return self._user_id

    def start_prefetch(self) -> None:
        if self._prefetch is None:
            self._prefetch = asyncio.create_task(self._store.get(self._user_id))

    async def recall(self) -> CallerRecord | None:
        if self._prefetch is None:
            self.start_prefetch()
        assert self._prefetch is not None
        try:
            return await self._prefetch
        except Exception:
            logger.exception("caller lookup failed")
            return None

    async def remember(
        self,
        *,
        name: str | None,
        facts: dict[str, str | int | None] | None,
    ) -> CallerRecord:
        if self.opted_out:
            raise ConsentError("caller declined to be remembered on this call")
        record = await self._store.save(
            self._user_id, consent=True, name=name, facts=facts
        )
        # A later recall in the same call should see what we just wrote.
        self._prefetch = asyncio.create_task(_completed(record))
        return record

    def decline(self) -> None:
        self.opted_out = True

    async def forget(self) -> bool:
        self.opted_out = True
        deleted = await self._store.forget(self._user_id)
        self._prefetch = asyncio.create_task(_completed(None))
        return deleted


async def _completed(value: CallerRecord | None) -> CallerRecord | None:
    return value
