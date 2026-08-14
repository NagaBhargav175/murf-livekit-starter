"""Day 8 — tests for the call outcome record.

The point of a dashboard is that its numbers can be trusted, so the thing under
test here is the definition of success itself, not the plumbing. Every case below
is a call someone could actually make.

None of this imports livekit: the classifier is a pure function of observed
signals, which is exactly why it was written as one.
"""

import sqlite3

import pytest

from analytics import (
    CallAnalyticsStore,
    CallOutcomeTracker,
    CallSignals,
    caller_ref,
    classify,
    is_successful,
)

CALLER = "caller_" + "a" * 32


class FakeItem:
    def __init__(self, role: str, text: str | None) -> None:
        self.role = role
        self.text_content = text


class FakeEvent:
    def __init__(self, item) -> None:
        self.item = item


class FakeCall:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeOutput:
    def __init__(self, output: str, is_error: bool = False) -> None:
        self.output = output
        self.is_error = is_error


class FakeToolEvent:
    def __init__(self, pairs) -> None:
        self._pairs = pairs

    def zipped(self):
        return self._pairs


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "calls.db"


def _helped_caller(**overrides) -> CallSignals:
    """The ordinary good call: they spoke, got steps, and got a number."""
    signals = CallSignals(
        caller_turns=4,
        agent_turns=5,
        guidance_given=True,
        helpline_given=True,
        duration_seconds=95.0,
    )
    for key, value in overrides.items():
        setattr(signals, key, value)
    return signals


# ----------------------------------------------------------- what success means


def test_guidance_plus_a_helpline_number_is_a_success() -> None:
    assert is_successful(_helped_caller())


def test_live_district_data_counts_instead_of_safety_steps() -> None:
    """A caller who asked "is there a flood warning" and got a real answer."""
    signals = _helped_caller(guidance_given=False, verified_lookup=True)
    assert is_successful(signals)


def test_an_escalation_ticket_is_a_success_on_its_own() -> None:
    """A trapped caller handed to the control room has been helped, full stop.

    No safety steps, no helpline number in the transcript — a human is now on it,
    which is the strongest outcome this agent can produce.
    """
    signals = CallSignals(
        caller_turns=3, escalation_created=True, duration_seconds=120.0
    )
    assert is_successful(signals)


def test_safety_steps_without_a_number_is_not_a_success() -> None:
    """The Day 2 failure, counted honestly: advice with nobody to call."""
    signals = _helped_caller(helpline_given=False)
    assert not is_successful(signals)
    assert classify(signals) == ("failed", "incomplete_task")


def test_a_number_without_any_guidance_is_not_a_success() -> None:
    """Refusing empty-handed. The caller heard 112 and nothing they could do."""
    signals = _helped_caller(guidance_given=False)
    assert not is_successful(signals)


def test_the_agent_talking_to_silence_is_never_a_success() -> None:
    """Everything the agent could say, said, to nobody.

    The greeting alone can contain a helpline number, so without the caller-turn
    requirement a call where the caller never spoke would score as a win.
    """
    signals = _helped_caller(caller_turns=0)
    assert not is_successful(signals)
    assert classify(signals) == ("failed", "no_response")


# ---------------------------------------------------------- why a call failed


@pytest.mark.parametrize(
    ("signals", "expected"),
    [
        (CallSignals(caller_turns=0), "no_response"),
        (CallSignals(caller_turns=2, agent_error=True), "agent_error"),
        (CallSignals(caller_turns=2, tool_errors=1), "tool_failure"),
        (CallSignals(caller_turns=2, escalation_declined=True), "caller_declined"),
        (
            CallSignals(caller_turns=2, silence_timeout=True, duration_seconds=70.0),
            "caller_silent",
        ),
        (CallSignals(caller_turns=1, duration_seconds=8.0), "caller_hung_up"),
        (
            CallSignals(caller_turns=5, guidance_given=True, duration_seconds=180.0),
            "incomplete_task",
        ),
    ],
)
def test_failure_reasons_are_specific(signals: CallSignals, expected: str) -> None:
    outcome, failure = classify(signals)
    assert outcome == "failed"
    assert failure == expected


def test_a_caller_who_got_help_then_went_quiet_still_counts_as_a_success() -> None:
    """Success is checked before any failure reason is looked for.

    Someone who got their answer and then stopped talking was helped. Grading
    that as a silence failure would punish the agent for a finished call.
    """
    assert classify(_helped_caller(silence_timeout=True)) == ("success", None)


# ------------------------------------------------------- reading the live call


def test_helpline_numbers_are_caught_as_the_agent_actually_says_them() -> None:
    """Spelled out one digit at a time, which is what the prompt demands."""
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_item(FakeEvent(FakeItem("assistant", "तुरंत एक एक दो पर फ़ोन करें।")))
    assert tracker.signals.helpline_given
    assert tracker.signals.agent_turns == 1


def test_safety_guidance_is_caught_from_the_prompt_s_own_vocabulary() -> None:
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_item(FakeEvent(FakeItem("assistant", "सबसे ऊँची मंज़िल पर चले जाइए।")))
    assert tracker.signals.guidance_given


def test_an_empty_transcription_is_not_the_caller_answering() -> None:
    """A cough, a door, a burst of line noise. Not a turn."""
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_item(FakeEvent(FakeItem("user", "   ")))
    tracker._on_item(FakeEvent(FakeItem("user", "मेरे गाँव में बाढ़ आ गई है")))
    assert tracker.signals.caller_turns == 1


def _lookup_signals(output: str) -> CallSignals:
    """Run one lookup tool result past the tracker and return what it observed."""
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_tools(
        FakeToolEvent([(FakeCall("lookup_district_disaster_info"), FakeOutput(output))])
    )
    return tracker.signals


# The three shapes lookup_district_disaster_info actually returns, copied from
# its own format strings. The versions these replaced were invented JSON the tool
# has never emitted, which is why the offline check passed here for weeks while
# doing nothing at all in production.
LIVE_PAYLOAD = (
    "DISASTER ALERT & SHELTER LOOKUP RESULT (Live API Data):\n"
    "- Timestamp of Data: 14 August 2026, 09:58 PM IST\n"
    "- District/City Queried: Patna\n"
    "- Rainfall / Precipitation: 42 mm\n"
    "- Disaster Weather Alert Status: HEAVY RAINFALL ALERT\n"
)

OFFLINE_PAYLOAD = (
    "DISASTER ALERT & SHELTER LOOKUP RESULT (Offline Fallback):\n"
    "- District Queried: Patna\n"
    "- Data Source Status: LIVE WEATHER SERVER UNREACHABLE / OFFLINE\n"
    "- Nearest Emergency Relief Shelter (Cached): Patna Flood Relief Camp & Shelter\n"
)

UNKNOWN_DISTRICT_PAYLOAD = (
    "DISASTER ALERT & SHELTER LOOKUP RESULT (District Not Recognised):\n"
    "- District Queried: कोई छोटा गाँव\n"
    "- Data Source Status: SERVICE REACHABLE, PLACE NAME NOT RECOGNISED\n"
)


def test_a_live_lookup_is_verified_information() -> None:
    signals = _lookup_signals(LIVE_PAYLOAD)
    assert signals.verified_lookup
    assert signals.tool_errors == 0


def test_an_offline_lookup_is_not_verified_information() -> None:
    """The tool answers even when Open-Meteo is down, with a cached shelter.

    That is a graceful failure and the Day 5 notes are proud of it, but it is not
    live data and must not be counted as though it were.
    """
    signals = _lookup_signals(OFFLINE_PAYLOAD)
    assert not signals.verified_lookup
    assert signals.tool_errors == 1


def test_an_unrecognised_district_is_not_verified_information() -> None:
    """The service answered and knew nothing. Still not live data.

    Distinct from the offline case on the wire — the caller is told their place
    name was not found rather than that the server is down — but identical here:
    nothing was verified, so nothing may be counted.
    """
    signals = _lookup_signals(UNKNOWN_DISTRICT_PAYLOAD)
    assert not signals.verified_lookup
    assert signals.tool_errors == 1


def test_a_refused_escalation_is_recorded_as_a_refusal_not_a_ticket() -> None:
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_tools(
        FakeToolEvent(
            [
                (
                    FakeCall("create_escalation"),
                    FakeOutput(
                        "Escalation request NOT created because the caller "
                        "declined consent. Do not create an escalation."
                    ),
                )
            ]
        )
    )
    assert not tracker.signals.escalation_created
    assert tracker.signals.escalation_declined


def test_a_created_escalation_is_recorded() -> None:
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_tools(
        FakeToolEvent(
            [
                (
                    FakeCall("create_escalation"),
                    FakeOutput("SUCCESS: Human escalation ticket created! ESC-1A2B3"),
                )
            ]
        )
    )
    assert tracker.signals.escalation_created


def test_a_returning_caller_is_noticed() -> None:
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_tools(
        FakeToolEvent(
            [(FakeCall("recall_caller"), FakeOutput("You have spoken to this caller"))]
        )
    )
    assert tracker.signals.returning_caller


def test_a_broken_tracker_never_reaches_the_caller() -> None:
    """A dashboard is not worth dropping an emergency call over.

    Every handler swallows its own errors, so an event shaped differently by a
    future livekit release degrades the count instead of killing the session.
    """
    tracker = CallOutcomeTracker(CallAnalyticsStore(":memory:"), "room", CALLER)
    tracker._on_item(FakeEvent(object()))  # no .role, no .text_content
    tracker._on_tools(object())  # no .zipped()
    assert tracker.signals.agent_turns == 0


# ------------------------------------------------------------------ the record


async def test_a_call_is_counted_only_once_it_has_ended(db_path) -> None:
    """An open call is neither a success nor a failure, and not in the total."""
    store = CallAnalyticsStore(db_path)
    await store.open_call("room-1", CALLER, "browser")

    assert await store.stats() == {
        "total": 0,
        "successful": 0,
        "failed": 0,
        "live": 1,
        "success_rate": 0.0,
    }

    await store.close_call("room-1", _helped_caller())

    assert await store.stats() == {
        "total": 1,
        "successful": 1,
        "failed": 0,
        "live": 0,
        "success_rate": 100.0,
    }


async def test_totals_survive_a_restart(db_path) -> None:
    """A second store over the same file is what a restarted worker sees."""
    store = CallAnalyticsStore(db_path)
    await store.open_call("room-1", CALLER, "browser")
    await store.close_call("room-1", _helped_caller())
    await store.open_call("room-2", CALLER, "sip")
    await store.close_call("room-2", CallSignals(caller_turns=0))

    stats = await CallAnalyticsStore(db_path).stats()
    assert stats["total"] == 2
    assert stats["successful"] == 1
    assert stats["failed"] == 1
    assert stats["success_rate"] == 50.0


async def test_a_call_the_worker_never_closed_is_swept(db_path) -> None:
    """A row nobody will ever close would inflate the live count forever."""
    store = CallAnalyticsStore(db_path)
    await store.open_call("room-orphan", CALLER, "browser")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("UPDATE call_records SET started_at = '2020-01-01T00:00:00+00:00'")
        conn.commit()
    finally:
        conn.close()

    assert await store.sweep_stale() == 1

    stats = await store.stats()
    assert stats == {
        "total": 1,
        "successful": 0,
        "failed": 1,
        "live": 0,
        "success_rate": 0.0,
    }


async def test_closing_the_same_call_twice_does_not_double_count(db_path) -> None:
    """The job can shut down for more than one reason at once."""
    store = CallAnalyticsStore(db_path)
    tracker = CallOutcomeTracker(store, "room-1", CALLER)
    await tracker.start()
    await tracker.finish("caller left")
    await tracker.finish("job shutdown")

    assert (await store.stats())["total"] == 1


async def test_the_silence_guard_s_reason_reaches_the_record(db_path) -> None:
    store = CallAnalyticsStore(db_path)
    tracker = CallOutcomeTracker(store, "room-1", CALLER)
    await tracker.start()
    tracker.signals.caller_turns = 2
    outcome, failure = await tracker.finish("caller silent after two re-prompts")

    assert (outcome, failure) == ("failed", "caller_silent")


# ------------------------------------------------------------------- privacy


def test_the_table_has_nowhere_to_put_a_caller_detail(db_path) -> None:
    """Step 6, enforced by the schema rather than by the dashboard.

    The cheapest way to guarantee a public page never shows a caller's name,
    location, phone number or transcript is to have no column that could hold
    one. If a future column arrives, this test is where the argument happens.
    """
    CallAnalyticsStore(db_path)._create_schema()
    conn = sqlite3.connect(db_path)
    try:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(call_records)")}
    finally:
        conn.close()

    assert columns == {
        "id",
        "call_id",
        "caller_ref",
        "channel",
        "started_at",
        "ended_at",
        "duration_seconds",
        "outcome",
        "failure_type",
        "guidance_given",
        "helpline_given",
        "verified_lookup",
        "escalation_created",
        "returning_caller",
        "caller_turns",
        "agent_turns",
        "tool_errors",
        "response_ms",
    }


def test_the_caller_identity_never_reaches_the_table() -> None:
    """caller_ref is stable enough to count callers, opaque enough to be nothing."""
    ref = caller_ref(CALLER)
    assert ref == caller_ref(CALLER)
    assert ref != caller_ref("caller_" + "b" * 32)
    assert CALLER not in ref
    assert len(ref) == 12
