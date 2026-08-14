"""Tests for Day 5 disaster lookup tool: live API fetching, graceful failure fallback, and LLM tool calling.

Day 9 moved this tool off the main agent. It now belongs to the shelter
specialist and nobody else, so the tool-calling test below runs against him —
whether a caller's question *reaches* him is the routing table's job, in
test_handoff.py.
"""

from unittest.mock import patch

import pytest
from livekit.agents import AgentSession, inference, llm

from disaster_tool import lookup_district_disaster_info
from handoff import CallContext, ShelterSpecialist


def _llm() -> llm.LLM:
    return inference.LLM(model="openai/gpt-4.1-mini")


@pytest.mark.asyncio
async def test_lookup_district_disaster_info_live() -> None:
    """Verify live API lookup for a valid district returns structured weather, alert, timestamp, and shelter info."""
    res = await lookup_district_disaster_info("Rampur")
    assert "DISASTER ALERT & SHELTER LOOKUP RESULT" in res
    assert "Timestamp of Data:" in res
    assert "Rampur" in res
    assert "Nearest Emergency Relief Shelter:" in res
    assert "0595-2350001 / 1078" in res


@pytest.mark.asyncio
async def test_lookup_district_disaster_info_fallback() -> None:
    """Verify graceful offline fallback when live weather API is unreachable."""
    with patch(
        "disaster_tool._fetch_live_weather_sync",
        side_effect=TimeoutError("Network timeout connecting to weather server"),
    ):
        res = await lookup_district_disaster_info("Patna")
        assert "Offline Fallback" in res
        assert "LIVE WEATHER SERVER UNREACHABLE / OFFLINE" in res
        assert "Patna Flood Relief Camp & Shelter" in res
        assert "0612-2210107 / 1078" in res


@pytest.mark.asyncio
async def test_specialist_invokes_disaster_tool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the specialist invokes lookup_district_disaster_info when asked about shelter or disaster alerts.

    His on_enter is silenced so the turn under test is the caller's question and
    not the briefing he was handed on arrival.
    """

    async def _stay_quiet(self) -> None:
        return None

    monkeypatch.setattr(ShelterSpecialist, "on_enter", _stay_quiet)

    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(ShelterSpecialist(CallContext(user_id="caller_test")))
        result = await session.run(
            user_input="Rampur mein weather alert kya hai aur nearest emergency shelter kahan hai?"
        )
        # Event 1: Tool invocation by LLM
        result.expect.next_event().is_function_call(
            name="lookup_district_disaster_info"
        )
        # Event 2: Tool execution result output
        result.expect.next_event().is_function_call_output()
        # Event 3: Assistant spoken response based on tool data
        await (
            result.expect.next_event()
            .is_message(role="assistant")
            .judge(
                judge,
                intent="""
                The response must provide disaster alert/weather status or emergency shelter details for Rampur in Hindi,
                mention that the data is from today or live update timestamp, and include shelter address or helpline info.
                """,
            )
        )
