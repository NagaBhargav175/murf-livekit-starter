"""Call outcomes for Rakshak — one row per call, written when the call ends.

Track: Disaster Response. The Day 8 brief asks each agent to say what a
successful call *is* before counting any, so here it is, in one sentence:

    A call succeeded when the caller left with something they can act on —
    either a human-help ticket was raised for them, or Rakshak gave them
    verified information (live district data or the safety steps for the
    disaster they are actually in) *together with* an emergency number.

Both halves matter. Safety steps without a number leaves a caller with advice
and nobody to call. A number without steps is the refusal-empty-handed failure
Day 2 spent the afternoon fixing. So the second clause requires both, and it
requires the caller to have actually spoken — an agent talking to silence has
not helped anyone.

A failed call is not a broken call. Most failures here are callers who hung up,
or went quiet, or asked one question and left. That is worth counting honestly
rather than rounding up.

What this module deliberately does not store: names, locations, phone numbers,
transcripts, or anything the caller said. The dashboard is a counter, not a
record, and the cheapest way to guarantee it never leaks a caller detail is to
never write one down. The only caller identifier here is a truncated SHA-256 of
the participant identity, which is enough to tell two calls apart and not enough
to be anything.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import sqlite3
import statistics
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger("agent.analytics")

_DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "rakshak.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS call_records (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id             TEXT UNIQUE NOT NULL,
    caller_ref          TEXT NOT NULL,
    channel             TEXT NOT NULL DEFAULT 'browser',
    started_at          TEXT NOT NULL,
    ended_at            TEXT,
    duration_seconds    REAL NOT NULL DEFAULT 0,
    outcome             TEXT NOT NULL DEFAULT 'in_progress',
    failure_type        TEXT,
    guidance_given      INTEGER NOT NULL DEFAULT 0,
    helpline_given      INTEGER NOT NULL DEFAULT 0,
    verified_lookup     INTEGER NOT NULL DEFAULT 0,
    escalation_created  INTEGER NOT NULL DEFAULT 0,
    returning_caller    INTEGER NOT NULL DEFAULT 0,
    caller_turns        INTEGER NOT NULL DEFAULT 0,
    agent_turns         INTEGER NOT NULL DEFAULT 0,
    tool_errors         INTEGER NOT NULL DEFAULT 0,
    response_ms         REAL
);

CREATE INDEX IF NOT EXISTS idx_call_records_started
    ON call_records (started_at DESC);
"""

# The emergency numbers, as the prompt tells Rakshak to say them: one digit at a
# time, spelled out, because the figure 112 is read aloud as एक सौ बारह and sends
# a frightened caller to the wrong place. The bare figures and the Roman
# spellings are here as a net for the turns where the model ignores that rule —
# the caller still heard a number, which is what this signal is measuring.
HELPLINE_MARKERS: tuple[str, ...] = (
    "एक एक दो",
    "एक शून्य आठ",
    "एक शून्य सात आठ",
    "one one two",
    "one zero eight",
    "one zero seven eight",
    "112",
    "108",
    "1078",
)

# Stems from the prompt's own SAFETY GUIDANCE section — higher ground, upper
# floor, moving water, the mains, tremors, windows, smoke, lifts, doors, shade,
# slopes, relief camps, a charged phone.
#
# Stems rather than whole sentences because the model paraphrases every turn,
# and matching a whole sentence would only ever find the one wording we guessed.
# This is a heuristic and it is logged as one: every classification writes the
# signals it fired on, so a number on the dashboard can always be traced back to
# why it was counted.
GUIDANCE_MARKERS: tuple[str, ...] = (
    "ऊँच",
    "ऊंच",
    "मंज़िल",
    "मंजिल",
    "बहते पानी",
    "पानी में",
    "बिजली",
    "झटक",
    "खिड़क",
    "धुआँ",
    "धुएँ",
    "धुंआ",
    "लिफ्ट",
    "दरवाज",
    "दरवाज़",
    "छाया",
    "ढलान",
    "सुरक्षित जगह",
    "चार्ज",
)

# शिविर was on that list until Day 9 and had to come off it. It names a place to
# go, not a thing to do, and once a whole specialist existed for relief camps the
# word started appearing in routing chatter — "मैं आपको बताऊँगा कि राहत शिविर
# कहाँ है" — rather than in safety advice. Every handoff was scoring the call as
# though guidance had been given, which inflated the one number on the dashboard
# that is supposed to be hard to earn. A shelter that was actually found is
# already counted, by verified_lookup.

# The lookup tool's own vocabulary. A tool that answered is verified information
# by definition; a tool that fell back to its offline payload is not.
_LOOKUP_TOOL = "lookup_district_disaster_info"
_ESCALATION_TOOL = "create_escalation"
_RECALL_TOOL = "recall_caller"

# The lookup tool answers in three shapes, and only one of them is live data:
#
#   "... LOOKUP RESULT (Live API Data):"           real weather, real shelter
#   "... LOOKUP RESULT (Offline Fallback):"        Open-Meteo unreachable, cached shelter
#   "... LOOKUP RESULT (District Not Recognised):" service fine, place name unknown
#
# Matched as a whitelist on the live shape, not a blocklist on the failures. The
# blocklist this replaced looked for a JSON field the tool has never emitted, so
# it never fired: every offline fallback was being counted as verified live
# information, which is the exact thing the Day 8 notes promised it was not. A
# whitelist fails the safe way — a fourth shape added later counts as unverified
# until somebody argues it into the numbers.
_LIVE_LOOKUP_MARKER = re.compile(r"\(Live API Data\)", re.IGNORECASE)

# A caller who spoke once and was gone inside this many seconds hung up; they did
# not work through a triage. Long enough to cover a greeting and one exchange.
HANGUP_SECONDS = 30.0

# A row left open by a worker that died mid-call. Nothing will ever close it, so
# the aggregate has to, or the totals drift upward forever.
STALE_CALL_MINUTES = 30


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def caller_ref(user_id: str) -> str:
    """A stable, opaque handle for one caller.

    Twelve hex characters is enough to tell two callers apart on a dashboard and
    not enough to be an identity. The participant identity itself never reaches
    this table.
    """
    return hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:12]


@dataclass
class CallSignals:
    """What was observed during one call, before anything is judged.

    Kept separate from the verdict so the classification is a pure function of
    observations and can be tested without a live session.
    """

    caller_turns: int = 0
    agent_turns: int = 0
    guidance_given: bool = False
    helpline_given: bool = False
    verified_lookup: bool = False
    escalation_created: bool = False
    escalation_declined: bool = False
    returning_caller: bool = False
    tool_errors: int = 0
    agent_error: bool = False
    silence_timeout: bool = False
    duration_seconds: float = 0.0

    def fired(self) -> list[str]:
        """The signal names that are true — logged so a count can be explained."""
        names = (
            "guidance_given",
            "helpline_given",
            "verified_lookup",
            "escalation_created",
            "escalation_declined",
            "agent_error",
            "silence_timeout",
        )
        return [name for name in names if getattr(self, name)]


def is_successful(signals: CallSignals) -> bool:
    """The success condition, and nothing else, in one place.

    See the module docstring. A human-help ticket is a success on its own — the
    caller has been handed to someone who can act. Otherwise the caller must have
    spoken, must have been given an emergency number, and must have been given
    either live district data or the safety steps for their disaster.
    """
    if signals.escalation_created:
        return True

    delivered_information = signals.guidance_given or signals.verified_lookup
    return (
        signals.caller_turns >= 1 and signals.helpline_given and delivered_information
    )


def failure_type(signals: CallSignals) -> str:
    """Why a call that did not succeed did not succeed.

    Ordered most specific first: a call can be several of these at once, and the
    most useful label is the one furthest from "something went wrong".
    """
    if signals.caller_turns == 0:
        return "no_response"
    if signals.agent_error:
        return "agent_error"
    if signals.tool_errors > 0:
        return "tool_failure"
    if signals.escalation_declined:
        return "caller_declined"
    if signals.silence_timeout:
        return "caller_silent"
    if signals.duration_seconds < HANGUP_SECONDS and not signals.guidance_given:
        return "caller_hung_up"
    return "incomplete_task"


def classify(signals: CallSignals) -> tuple[str, str | None]:
    """Return ``(outcome, failure_type)`` for a finished call."""
    if is_successful(signals):
        return "success", None
    return "failed", failure_type(signals)


class CallAnalyticsStore:
    """SQLite-backed call outcome store, sharing rakshak.db with the rest.

    Same threading discipline as :mod:`memory` — a short-lived connection inside
    a worker thread per operation, because blocking the event loop on sqlite
    would stall the audio pipeline for the length of the query.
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
            logger.info("call analytics ready at %s", self._path)

    # ------------------------------------------------------------------ writes

    def _open_sync(self, call_id: str, ref: str, channel: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO call_records (call_id, caller_ref, channel, started_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(call_id) DO NOTHING
                """,
                (call_id, ref, channel, _now_iso()),
            )

    async def open_call(self, call_id: str, user_id: str, channel: str) -> None:
        """Record that a call started. Outcome stays ``in_progress`` until it ends."""
        await self.ensure_schema()
        await asyncio.to_thread(self._open_sync, call_id, caller_ref(user_id), channel)

    def _close_sync(
        self,
        call_id: str,
        signals: CallSignals,
        outcome: str,
        failure: str | None,
        response_ms: float | None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE call_records SET
                    ended_at           = ?,
                    duration_seconds   = ?,
                    outcome            = ?,
                    failure_type       = ?,
                    guidance_given     = ?,
                    helpline_given     = ?,
                    verified_lookup    = ?,
                    escalation_created = ?,
                    returning_caller   = ?,
                    caller_turns       = ?,
                    agent_turns        = ?,
                    tool_errors        = ?,
                    response_ms        = ?
                WHERE call_id = ?
                """,
                (
                    _now_iso(),
                    round(signals.duration_seconds, 2),
                    outcome,
                    failure,
                    int(signals.guidance_given),
                    int(signals.helpline_given),
                    int(signals.verified_lookup),
                    int(signals.escalation_created),
                    int(signals.returning_caller),
                    signals.caller_turns,
                    signals.agent_turns,
                    signals.tool_errors,
                    response_ms,
                    call_id,
                ),
            )

    async def close_call(
        self,
        call_id: str,
        signals: CallSignals,
        response_ms: float | None = None,
    ) -> tuple[str, str | None]:
        """Judge the call, write the verdict, and return it."""
        await self.ensure_schema()
        outcome, failure = classify(signals)
        await asyncio.to_thread(
            self._close_sync, call_id, signals, outcome, failure, response_ms
        )
        logger.info(
            "call %s → %s%s (%.1fs, %d caller turns, signals: %s)",
            call_id,
            outcome,
            f"/{failure}" if failure else "",
            signals.duration_seconds,
            signals.caller_turns,
            ", ".join(signals.fired()) or "none",
        )
        return outcome, failure

    def _sweep_sync(self) -> int:
        cutoff = (
            datetime.now(timezone.utc) - timedelta(minutes=STALE_CALL_MINUTES)
        ).isoformat(timespec="seconds")
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE call_records
                SET outcome = 'failed', failure_type = 'abandoned', ended_at = ?
                WHERE outcome = 'in_progress' AND started_at < ?
                """,
                (_now_iso(), cutoff),
            )
            return cursor.rowcount

    async def sweep_stale(self) -> int:
        """Close rows left open by a worker that died mid-call.

        Without this the totals only ever climb: a row nobody will close is
        counted as neither a success nor a failure, forever.
        """
        await self.ensure_schema()
        swept = await asyncio.to_thread(self._sweep_sync)
        if swept:
            logger.info("swept %d abandoned call record(s)", swept)
        return swept

    # ------------------------------------------------------------------- reads

    def _stats_sync(self) -> dict:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    SUM(outcome != 'in_progress')                      AS total,
                    SUM(outcome = 'success')                           AS successful,
                    SUM(outcome = 'failed')                            AS failed,
                    SUM(outcome = 'in_progress')                       AS live
                FROM call_records
                """
            ).fetchone()
        total = row["total"] or 0
        successful = row["successful"] or 0
        return {
            "total": total,
            "successful": successful,
            "failed": row["failed"] or 0,
            "live": row["live"] or 0,
            "success_rate": round(successful / total * 100, 1) if total else 0.0,
        }

    async def stats(self) -> dict:
        """Totals, as the dashboard shows them. ``in_progress`` is not a total."""
        await self.ensure_schema()
        return await asyncio.to_thread(self._stats_sync)


class CallOutcomeTracker:
    """Watches one call and decides, when it ends, whether it worked.

    Everything it needs comes off session events the pipeline already emits, so
    there is nothing to instrument in the conversation itself and no way for a
    tracker failure to reach the caller — every handler swallows its own errors.
    A dashboard is not worth dropping an emergency call over.
    """

    def __init__(
        self,
        store: CallAnalyticsStore,
        call_id: str,
        user_id: str,
        channel: str = "browser",
    ) -> None:
        self._store = store
        self._call_id = call_id
        self._user_id = user_id
        self._channel = channel
        self._started = time.monotonic()
        self._closed = False
        self.signals = CallSignals()
        # Response latency is assembled per agent reply: the turn-detection
        # delay, plus time to the model's first token, plus time to Falcon's
        # first audio byte. Summing them per speech is the only way to get "how
        # long after the caller stopped talking did she start" — no single
        # metric spans that gap.
        self._latency: dict[str, dict[str, float]] = {}

    @property
    def channel(self) -> str:
        return self._channel

    async def start(self) -> None:
        try:
            # Opening a call is also when we tidy up calls that never closed —
            # the worker that writes the rows is the only thing that should be
            # editing them, and this is the one moment it is reliably running.
            await self._store.sweep_stale()
            await self._store.open_call(self._call_id, self._user_id, self._channel)
        except Exception:
            logger.exception("could not open the call record, continuing without it")

    def attach(self, session) -> None:
        session.on("conversation_item_added", self._on_item)
        session.on("function_tools_executed", self._on_tools)
        session.on("metrics_collected", self._on_metrics)
        session.on("error", self._on_error)

    # ---------------------------------------------------------------- handlers

    def _on_item(self, ev) -> None:
        try:
            item = ev.item
            text = getattr(item, "text_content", None)
            role = getattr(item, "role", None)
            if role == "user":
                # An empty user item is a transcription that produced nothing —
                # noise, a cough, a door. It is not the caller answering.
                if text and text.strip():
                    self.signals.caller_turns += 1
            elif role == "assistant" and text:
                self.signals.agent_turns += 1
                self._scan_agent_turn(text)
        except Exception:
            logger.exception("conversation item could not be counted")

    def _scan_agent_turn(self, text: str) -> None:
        lowered = text.lower()
        if not self.signals.helpline_given and any(
            marker in text or marker in lowered for marker in HELPLINE_MARKERS
        ):
            self.signals.helpline_given = True
        if not self.signals.guidance_given and any(
            marker in text for marker in GUIDANCE_MARKERS
        ):
            self.signals.guidance_given = True

    def _on_tools(self, ev) -> None:
        try:
            for call, output in ev.zipped():
                name = getattr(call, "name", "")
                text = getattr(output, "output", "") or ""
                if getattr(output, "is_error", False):
                    self.signals.tool_errors += 1
                    continue

                if name == _LOOKUP_TOOL:
                    # The tool answers even when Open-Meteo is unreachable, with
                    # a cached shelter, and it answers when it simply does not
                    # know the place name. Both are graceful failures rather than
                    # verified information, so only the live shape counts.
                    if _LIVE_LOOKUP_MARKER.search(text):
                        self.signals.verified_lookup = True
                    else:
                        self.signals.tool_errors += 1
                elif name == _ESCALATION_TOOL:
                    if text.startswith("SUCCESS:"):
                        self.signals.escalation_created = True
                    elif "declined consent" in text:
                        self.signals.escalation_declined = True
                elif name == _RECALL_TOOL and not text.startswith("No record found"):
                    self.signals.returning_caller = True
        except Exception:
            logger.exception("tool results could not be counted")

    def _on_metrics(self, ev) -> None:
        try:
            metrics = ev.metrics
            speech_id = getattr(metrics, "speech_id", None)
            if not speech_id or getattr(metrics, "cancelled", False):
                return
            leg = self._latency.setdefault(speech_id, {})
            kind = getattr(metrics, "type", "")
            if kind == "eou_metrics":
                leg["eou"] = metrics.end_of_utterance_delay
            elif kind == "llm_metrics":
                leg["llm"] = metrics.ttft
            elif kind == "tts_metrics":
                leg.setdefault("tts", metrics.ttfb)
        except Exception:
            logger.exception("latency metrics could not be counted")

    def _on_error(self, ev) -> None:
        self.signals.agent_error = True
        logger.warning(
            "session error recorded against call %s: %s",
            self._call_id,
            getattr(ev, "error", None),
        )

    # ------------------------------------------------------------------ finish

    def response_ms(self) -> float | None:
        """Median time from the caller falling silent to Rakshak speaking.

        Median, not mean: one cold-start reply at the top of a call would drag a
        mean far away from what the rest of the call actually felt like.
        """
        complete = [
            legs["llm"] + legs["tts"] + legs.get("eou", 0.0)
            for legs in self._latency.values()
            if "llm" in legs and "tts" in legs
        ]
        if not complete:
            return None
        return round(statistics.median(complete) * 1000, 1)

    def note_silence_timeout(self) -> None:
        """SilenceGuard is closing the call because the caller stopped answering."""
        self.signals.silence_timeout = True

    async def finish(self, reason: str | None = None) -> tuple[str, str | None] | None:
        """Write the verdict. Safe to call twice; only the first one lands."""
        if self._closed:
            return None
        self._closed = True
        self.signals.duration_seconds = time.monotonic() - self._started
        if reason and "silent" in reason.lower():
            self.signals.silence_timeout = True
        try:
            return await self._store.close_call(
                self._call_id, self.signals, self.response_ms()
            )
        except Exception:
            logger.exception("could not write the call outcome for %s", self._call_id)
            return None
