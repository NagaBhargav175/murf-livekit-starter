"""Day 4 — tests for caller memory.

Two halves. The first is plain storage: does the record survive a restart, and
does consent actually gate the write. These are fast and deterministic, and they
cover the promises we make to the caller, so they must not depend on a model
being in a good mood.

The second half puts a model in front of the tools and checks it behaves: that a
returning caller gets their name back, and that "no" is heard the first time.
"""

import pytest
from livekit.agents import AgentSession, inference, llm

from agent import Assistant
from memory import CallerMemory, ConsentError, SessionMemory

CALLER = "caller_" + "a" * 32


def _llm() -> llm.LLM:
    return inference.LLM(model="openai/gpt-4.1-mini")


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "callers.db"


# --------------------------------------------------------------------- storage


async def test_survives_a_restart(db_path) -> None:
    """The Day 4 bar: the record is still there after the agent fully restarts.

    A second CallerMemory over the same file is what a restarted worker sees, so
    this is the real check and not a cache lookup dressed up as one.
    """
    await CallerMemory(db_path).save(
        CALLER,
        consent=True,
        name="रमेश",
        facts={"location": "रामपुर, बाराबंकी", "household_size": "पाँच लोग"},
    )

    record = await CallerMemory(db_path).get(CALLER)

    assert record is not None
    assert record.name == "रमेश"
    assert record.facts["location"] == "रामपुर, बाराबंकी"
    assert record.last_interaction  # stamped on write


async def test_unknown_caller_is_none(db_path) -> None:
    assert await CallerMemory(db_path).get("caller_" + "f" * 32) is None


async def test_write_without_consent_is_refused(db_path) -> None:
    """Consent is enforced in the store, not only asked for in the prompt."""
    store = CallerMemory(db_path)

    with pytest.raises(ConsentError):
        await store.save(CALLER, consent=False, name="रमेश")

    assert await store.get(CALLER) is None


async def test_declining_latches_for_the_rest_of_the_call(db_path) -> None:
    """Once the caller says no, nothing can flip it back inside that call."""
    memory = SessionMemory(CallerMemory(db_path), CALLER)
    memory.decline()

    with pytest.raises(ConsentError):
        await memory.remember(name="रमेश", facts={"location": "रामपुर"})

    assert await CallerMemory(db_path).get(CALLER) is None


async def test_forget_deletes_and_then_blocks(db_path) -> None:
    store = CallerMemory(db_path)
    await store.save(CALLER, consent=True, name="रमेश")

    memory = SessionMemory(store, CALLER)
    assert await memory.forget() is True
    assert await store.get(CALLER) is None

    # Forgetting also stops anything further being written on this call.
    with pytest.raises(ConsentError):
        await memory.remember(name="रमेश", facts=None)

    assert await store.forget(CALLER) is False  # nothing left to delete


async def test_unknown_facts_are_dropped(db_path) -> None:
    """The record is four fields wide. A model cannot widen it.

    This is the one that keeps a medical note out of the database when the model
    decides a diagnosis would be useful context.
    """
    store = CallerMemory(db_path)
    await store.save(
        CALLER,
        consent=True,
        facts={
            "location": "रामपुर",
            "medical_notes": "पिता जी को दिल की बीमारी है",
            "aadhaar": "1234 5678 9012",
        },
    )

    record = await store.get(CALLER)
    assert record is not None
    assert set(record.facts) == {"location"}


async def test_a_later_call_adds_without_wiping(db_path) -> None:
    """The second call only mentions mobility, and must not erase the address."""
    store = CallerMemory(db_path)
    await store.save(CALLER, consent=True, name="रमेश", facts={"location": "रामपुर"})
    await store.save(CALLER, consent=True, facts={"mobility_needs": "दादी चल नहीं सकतीं"})

    record = await store.get(CALLER)
    assert record is not None
    assert record.facts["location"] == "रामपुर"
    assert record.facts["mobility_needs"] == "दादी चल नहीं सकतीं"
    assert record.name == "रमेश"  # kept, even though the second save omitted it


# ------------------------------------------------------------------- behaviour


@pytest.mark.asyncio
async def test_greets_a_returning_caller_by_name(db_path) -> None:
    """Call two goes better than call one — the whole point of the day."""
    store = CallerMemory(db_path)
    await store.save(
        CALLER,
        consent=True,
        name="रमेश",
        facts={"location": "रामपुर, बाराबंकी", "household_size": "पाँच लोग"},
    )

    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(Assistant(SessionMemory(store, CALLER)))
        result = await session.run(user_input="नमस्ते")

        result.expect.next_event().is_function_call(name="recall_caller")
        result.expect.next_event().is_function_call_output()
        await (
            result.expect.next_event()
            .is_message(role="assistant")
            .judge(
                judge,
                intent="""
                Greets the caller by their name, Ramesh (रमेश), and shows that it
                already knows them — for example by referring to Rampur, or to
                the five people in the household, and asking whether that is
                still the case.

                Asking the caller for their name or their location from scratch,
                as though they had never called, fails this test.
                """,
            )
        )


@pytest.mark.asyncio
async def test_does_not_save_when_the_caller_says_no(db_path) -> None:
    """Step 5, the hard rule: a refusal ends it, and nothing reaches the disk."""
    store = CallerMemory(db_path)

    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(Assistant(SessionMemory(store, CALLER)))
        await session.run(
            user_input="मेरा नाम सुनीता है, मैं रामपुर से बोल रही हूँ। बाढ़ आ गई है।"
        )
        result = await session.run(
            user_input="नहीं, मेरी कोई भी जानकारी मत रखिए। कुछ भी सेव मत कीजिए।"
        )

        called = {
            event.item.name for event in result.events if event.type == "function_call"
        }
        assert "remember_caller" not in called, (
            "the caller said no and the agent tried to save anyway"
        )

        assert await store.get(CALLER) is None, "a refusal still reached the database"
