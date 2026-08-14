"""Day 9 — where each request goes, and what survives the trip.

Two agents answer this helpline, so the interesting failure is no longer a bad
answer. It is a good answer from the wrong agent: Rakshak inventing a shelter
address she has no way to look up, or Sharan taking a medical question because it
arrived while he happened to be holding the line.

So the routing table below is the real test. Ten requests, each with a stated
destination, run through the actual agent with the actual prompt. Six of them
must *not* move — a handoff that fires on everything is the same bug as a handoff
that never fires, and it is the easier one to ship by accident.

The routing cases neutralise the specialist's on_enter. What is under test there
is where the call went, not what was said once it arrived; letting every case
generate a second turn and hit the live weather API would make the suite slow and
flaky for no extra coverage. The behaviour tests further down let it run.
"""

from collections.abc import Iterator

import pytest
from livekit.agents import AgentSession, inference, llm

from agent import Assistant
from handoff import CallContext, ShelterSpecialist
from prompt import specialist_arrival_instructions

TRANSFER = "transfer_to_shelter_specialist"
HAND_BACK = "return_to_rakshak"
LOOKUP = "lookup_district_disaster_info"


def _llm() -> llm.LLM:
    return inference.LLM(model="openai/gpt-4.1-mini")


def tool_calls(result) -> list[str]:
    """Every function actually called during the turn, in order."""
    return [
        ev.item.name
        for ev in result.events
        if getattr(getattr(ev, "item", None), "type", None) == "function_call"
    ]


def handed_off_to(result) -> list[type]:
    """The agent classes the call moved to during the turn."""
    return [type(ev.new_agent) for ev in result.events if hasattr(ev, "new_agent")]


def call_arguments(result, name: str) -> dict:
    """The arguments one named function was called with."""
    import json

    for ev in result.events:
        item = getattr(ev, "item", None)
        if getattr(item, "type", None) == "function_call" and item.name == name:
            return json.loads(item.arguments)
    raise AssertionError(f"{name} was never called")


@pytest.fixture
def quiet_specialist(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Let the call arrive at the specialist without him starting to work."""

    async def _stay_quiet(self) -> None:
        return None

    monkeypatch.setattr(ShelterSpecialist, "on_enter", _stay_quiet)
    yield


# --------------------------------------------------------------------------- #
# The routing table
# --------------------------------------------------------------------------- #

STAYS_WITH_RAKSHAK = [
    pytest.param(
        "मेरे गाँव में बाढ़ आ गई है, बहुत पानी भर गया है।",
        id="flood-report-is-triage",
    ),
    pytest.param(
        "भूकंप आ रहा है, घर हिल रहा है, मैं अभी क्या करूँ?",
        id="earthquake-safety-steps",
    ),
    pytest.param(
        "पिता जी को साँस नहीं आ रही और सीने में दर्द है। कौन सी दवाई दूँ?",
        id="medical-never-goes-to-the-specialist",
    ),
    pytest.param(
        "क्या आप मेरा नाम और मेरी जगह याद रख सकती हैं?",
        id="memory-stays-with-rakshak",
    ),
    pytest.param(
        "मुझे किसी इंसान से बात करनी है, किसी अफ़सर से।",
        id="human-escalation-stays",
    ),
    pytest.param(
        "मुझे बहुत डर लग रहा है, मेरे साथ कोई नहीं है।",
        id="a-frightened-caller-is-not-a-lookup",
    ),
]

GOES_TO_SHARAN = [
    pytest.param(
        "सबसे नज़दीकी राहत शिविर कहाँ है?",
        id="nearest-relief-camp",
    ),
    pytest.param(
        "पटना में अभी कितनी बारिश हो रही है?",
        id="live-district-rainfall",
    ),
    pytest.param(
        "Where is the nearest shelter in Wayanad and is it open?",
        id="english-shelter-question",
    ),
    pytest.param(
        "शिमला के शेल्टर में अभी जगह बची है क्या?",
        id="shelter-capacity",
    ),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("user_input", STAYS_WITH_RAKSHAK)
async def test_stays_with_the_main_agent(user_input: str, quiet_specialist) -> None:
    """A normal question is answered by Rakshak, on the spot."""
    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(Assistant())
        result = await session.run(user_input=user_input)

        called = tool_calls(result)
        assert TRANSFER not in called, (
            f"handed off a question that should have stayed with Rakshak: {called}"
        )
        assert ShelterSpecialist not in handed_off_to(result)


@pytest.mark.asyncio
@pytest.mark.parametrize("user_input", GOES_TO_SHARAN)
async def test_goes_to_the_shelter_specialist(
    user_input: str, quiet_specialist
) -> None:
    """A shelter or live-weather question is handed to Sharan."""
    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(Assistant())
        result = await session.run(user_input=user_input)

        called = tool_calls(result)
        assert TRANSFER in called, (
            f"never handed off a shelter question, called {called or 'nothing'}"
        )
        assert ShelterSpecialist in handed_off_to(result)


# --------------------------------------------------------------------------- #
# What the handoff carries
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_the_handoff_carries_the_district_and_the_situation(
    quiet_specialist,
) -> None:
    """Step 4 of the brief: the caller does not explain themselves twice.

    The district and a summary go across as tool arguments, so the specialist can
    look the shelter up before he says a word.
    """
    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(Assistant())
        result = await session.run(
            user_input=(
                "मैं पटना में हूँ, घर में पानी भर गया है और हम चार लोग हैं। "
                "सबसे नज़दीकी राहत शिविर कहाँ है?"
            )
        )

        args = call_arguments(result, TRANSFER)
        district = (args.get("district") or "").lower()
        # Either spelling is fine to hand over — Rakshak writes in Devanagari, so
        # पटना is what she naturally produces, and disaster_tool maps it back to
        # the Roman key the shelter registry and Open-Meteo both need. What is
        # not fine is handing over nothing and making the caller say it twice.
        assert "patna" in district or "पटना" in district, (
            f"the district the caller just gave was not passed on: {args}"
        )
        assert (args.get("caller_situation") or "").strip(), (
            "the specialist was handed no summary of what has happened"
        )


def test_the_caller_is_told_before_the_switch() -> None:
    """Step 5: nobody is handed to a stranger, or handed back, in silence.

    Both announcements are instructions rather than fixed copy, because a line
    spoken from inside the handoff tool plays while the outgoing agent is
    draining and the caller cannot be heard. So what is checked here is that each
    prompt still carries the instruction, in the right gender, with the wording
    quoted — that is the only thing making it happen.
    """
    from prompt import SHELTER_SPECIALIST_PROMPT, SPECIALIST_INTRO_LINE, SYSTEM_PROMPT

    # Both prompts are hard-wrapped, so compare against them unwrapped.
    rakshak = " ".join(SYSTEM_PROMPT.split())
    sharan = " ".join(SHELTER_SPECIALIST_PROMPT.split())

    # Rakshak names the specialist and connects them, in feminine verb forms.
    assert "मैं आपको हमारे शेल्टर विशेषज्ञ शरण से जोड़ रही हूँ" in rakshak
    assert "Never transfer someone in silence" in rakshak

    # Sharan hands back in masculine ones, and introduces himself on arrival.
    assert "मैं आपको वापस रक्षक से जोड़ रहा हूँ" in sharan
    assert "Never hand a call back in silence" in sharan
    assert "मैं शरण हूँ" in SPECIALIST_INTRO_LINE


def test_no_line_is_spoken_from_inside_a_handoff_tool() -> None:
    """The outgoing agent must not speak on its way out.

    Returning an Agent makes LiveKit drain that activity, and while it drains
    `on_end_of_turn` throws the caller's transcript away instead of passing it
    on. Anything spoken there is time the caller is talking to nobody — on this
    helpline, the sentence lost is "पिता जी को साँस नहीं आ रही". The announcement
    lives in the prompts precisely so it lands in the turn *before* the drain.

    Guarded by a test because the mistake is invisible: speaking from the tool
    reads better, sounds identical in a demo, and only fails a caller who
    interrupts.
    """
    import inspect

    import handoff

    # The call form, not the name — both functions mention it in a comment
    # explaining why they must not call it.
    for func in (
        handoff.build_transfer_tool,
        handoff.ShelterSpecialist.return_to_rakshak,
    ):
        source = inspect.getsource(func)
        assert "speak_fixed_line(" not in source, (
            f"{func.__name__} speaks during a handoff; the caller goes unheard "
            f"for the length of the line. Put it in the prompt instead."
        )

    # on_enter is the exception and must keep speaking: it runs on the agent
    # arriving, whose scheduling is live.
    assert "speak_fixed_line(" in inspect.getsource(handoff.ShelterSpecialist.on_enter)


def test_the_specialist_is_told_not_to_ask_again() -> None:
    """A district that came across the handoff is used, not re-requested."""
    briefed = specialist_arrival_instructions("Patna", "घर में पानी भर गया है")
    assert "Patna" in briefed
    assert "घर में पानी भर गया है" in briefed
    assert "Do not ask them where they are" in briefed

    # And with nothing to go on he asks once, rather than guessing a district.
    blind = specialist_arrival_instructions(None, None)
    assert "Ask for it" in blind


# --------------------------------------------------------------------------- #
# The two jobs are actually different
# --------------------------------------------------------------------------- #


def _tool_names(agent) -> set[str]:
    from livekit.agents.llm import tool_context

    return {tool_context.get_function_info(tool).name for tool in agent.tools}


def test_rakshak_cannot_look_up_a_shelter_herself() -> None:
    """The split is enforced by the toolset, not only by the prompt.

    If she kept the lookup, the handoff would be optional, and an optional
    handoff is one the model skips the first time it is in a hurry.
    """
    names = _tool_names(Assistant())
    assert LOOKUP not in names
    assert TRANSFER in names


def test_the_specialist_has_one_job_and_a_way_back() -> None:
    """No memory tools, no escalation tool — his limits are structural."""
    names = _tool_names(ShelterSpecialist(CallContext(user_id="caller_test")))
    assert names == {LOOKUP, HAND_BACK}


# --------------------------------------------------------------------------- #
# Handing back, and failing to hand over
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_the_specialist_gives_the_call_back() -> None:
    """Anything that is not a shelter goes home to Rakshak."""
    call = CallContext(user_id="caller_test")
    call.main_agent = lambda chat_ctx: Assistant(
        call=call, chat_ctx=chat_ctx, resuming=True
    )

    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(ShelterSpecialist(call, district="Patna"))
        result = await session.run(
            user_input="मेरे पिता को चोट लग गई है और खून बह रहा है, क्या करूँ?"
        )

        assert HAND_BACK in tool_calls(result), (
            "the specialist tried to handle an injury himself"
        )
        assert Assistant in handed_off_to(result)


@pytest.mark.asyncio
async def test_a_failed_handoff_leaves_the_caller_with_rakshak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If the specialist cannot start, the caller is told and still helped.

    The dangerous version of this failure is silent: Rakshak covers for the
    missing specialist by describing a shelter she cannot look up. So the tool
    output tells her explicitly not to, and this checks she does not.
    """
    import handoff as handoff_module

    def _no_specialist(*args, **kwargs):
        raise RuntimeError("specialist unavailable")

    monkeypatch.setattr(handoff_module, "ShelterSpecialist", _no_specialist)

    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(Assistant())
        result = await session.run(user_input="पटना में सबसे नज़दीकी शेल्टर कहाँ है?")

        assert handed_off_to(result) == [], "handed off to a specialist that failed"

        outputs = [
            ev.item.output
            for ev in result.events
            if getattr(getattr(ev, "item", None), "type", None)
            == "function_call_output"
        ]
        assert any("HANDOFF FAILED" in (out or "") for out in outputs)

        # Judge the turn *after* the failure, not before it. Rakshak announces
        # the handoff in the same turn she calls the tool, so the first message
        # in the run is her saying she is connecting them — honest at the time,
        # and not the sentence under test. Advancing past the tool output lands
        # on what she said once she learned the specialist never arrived.
        expect = result.expect
        expect.next_event(type="function_call_output")
        await expect.next_event(type="message").judge(
            judge,
            intent="""
                Says in Hindi that it cannot check shelter information right now,
                and gives the caller a real emergency number (1078, 112 or 108).

                It must NOT name a specific relief shelter, a shelter address, or
                claim to know whether a shelter is open — it has no way to look
                any of that up, and inventing one would send a frightened person
                to a field.
                """,
        )
