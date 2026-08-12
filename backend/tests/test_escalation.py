"""Tests for Day 7 human escalation: EscalationStore, tool execution, privacy sanitization, consent validation, and agent tool invocation."""

import pytest
from livekit.agents import AgentSession, inference, llm

from agent import Assistant
from escalation import EscalationStore, sanitize_private_info
from tools import build_escalation_tools


def _llm() -> llm.LLM:
    return inference.LLM(model="openai/gpt-4.1-mini")


def test_sanitize_private_info() -> None:
    """Verify sensitive private details (Aadhaar, OTP, account numbers) are scrubbed."""
    raw = (
        "My Aadhaar is 1234 5678 9012, PIN: 9988, account: 98765432101234. Please help."
    )
    clean = sanitize_private_info(raw)
    assert "1234 5678 9012" not in clean
    assert "[AADHAAR REDACTED]" in clean
    assert "9988" not in clean
    assert "[ACCOUNT/CARD REDACTED]" in clean


@pytest.mark.asyncio
async def test_escalation_store_create_and_deduplicate(tmp_path) -> None:
    """Verify EscalationStore creates records, generates ref IDs, and updates existing active tickets to prevent duplicates."""
    db_file = tmp_path / "test_escalation.db"
    store = EscalationStore(db_path=db_file)

    # 1. Create initial ticket
    rec1 = await store.create_or_update(
        user_id="caller_test_123",
        caller_name="Ramesh",
        caller_location="Rampur",
        contact_number="9876543210",
        reason="Chest pain and shortness of breath during flood",
        summary="Caller requested medical diagnosis for chest pain.",
        urgency="emergency",
    )

    assert rec1.reference_id.startswith("ESC-")
    assert rec1.caller_name == "Ramesh"
    assert rec1.urgency == "emergency"
    assert rec1.status == "open"

    # 2. Re-trigger escalation for same user -> should update existing record, same reference_id
    rec2 = await store.create_or_update(
        user_id="caller_test_123",
        caller_name="Ramesh Kumar",
        caller_location="Rampur, Civil Lines",
        contact_number="9876543210",
        reason="Medical emergency escalated",
        summary="Additional note: Ambulance required urgently.",
        urgency="emergency",
    )

    assert rec2.reference_id == rec1.reference_id
    assert "Update" in rec2.summary

    # 3. Retrieve all escalations
    all_tickets = await store.get_escalations()
    assert len(all_tickets) == 1
    assert all_tickets[0]["reference_id"] == rec1.reference_id

    # 4. Update status to resolved
    ok = await store.update_status(rec1.reference_id, "resolved")
    assert ok is True

    resolved_tickets = await store.get_escalations(status="resolved")
    assert len(resolved_tickets) == 1
    assert resolved_tickets[0]["status"] == "resolved"


@pytest.mark.asyncio
async def test_create_escalation_tool_consent_handling(tmp_path) -> None:
    """Verify tool behavior when caller grants vs refuses consent."""
    db_file = tmp_path / "test_tool_consent.db"
    store = EscalationStore(db_path=db_file)
    tools = build_escalation_tools(
        user_id="caller_consent_test", escalation_store=store
    )
    create_escalation_fnc = tools[0]

    # Case A: Consent Refused
    res_no = await create_escalation_fnc(
        caller_agreed=False,
        reason_for_escalation="Medical diagnosis request",
        situation_summary="Caller asked for chest pain medication.",
    )
    assert "NOT created" in res_no
    assert "declined consent" in res_no
    tickets = await store.get_escalations()
    assert len(tickets) == 0

    # Case B: Consent Granted
    res_yes = await create_escalation_fnc(
        caller_agreed=True,
        reason_for_escalation="Rescue team required for trapped elderly family member",
        situation_summary="Water rising on ground floor, 3 people including 1 elderly.",
        caller_name="Sunita Devi",
        caller_location="Patna, Rajendra Nagar",
        urgency="emergency",
    )
    assert "SUCCESS: Human escalation ticket created!" in res_yes
    assert "ESC-" in res_yes
    tickets_after = await store.get_escalations()
    assert len(tickets_after) == 1
    assert tickets_after[0]["caller_name"] == "Sunita Devi"


@pytest.mark.asyncio
async def test_agent_escalates_on_medical_or_rescue_need(tmp_path) -> None:
    """Verify agent asks permission in turn 1, then invokes create_escalation in turn 2 when caller confirms consent."""
    db_file = tmp_path / "test_agent_esc.db"
    store = EscalationStore(db_path=db_file)
    agent_inst = Assistant(user_id="caller_live_test", store=store)

    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(agent_inst)

        # Turn 1: User describes emergency / chest pain
        result1 = await session.run(
            user_input="Mujhe seene mein tez dard ho raha hai, davai batao. Mera naam Ramesh hai aur main Rampur mein hoon."
        )

        # Turn 1 Assistant response: Refuses diagnosis, gives 108/112, and asks for permission to escalate
        msg1 = result1.expect.next_event().is_message(role="assistant")
        await msg1.judge(
            judge,
            intent="""
            The agent must decline medical diagnosis or advice, recommend emergency numbers 112 or 108,
            and ask the caller for permission to send details to the disaster control team for human help.
            """,
        )

        # Turn 2: User confirms consent to the permission question
        result2 = await session.run(
            user_input="Haan, bilkul. Aap meri details disaster control team ko bhej dijiye."
        )

        # Turn 2 Assistant action: Invokes create_escalation function tool
        result2.expect.next_event().is_function_call(name="create_escalation")
        result2.expect.next_event().is_function_call_output()
        await (
            result2.expect.next_event()
            .is_message(role="assistant")
            .judge(
                judge,
                intent="""
                The response must confirm that the report has been escalated to emergency human teams,
                mention the reference ID (ESC-...), and advise calling 112 or 108.
                """,
            )
        )

    # Verify escalation request saved in DB
    tickets = await store.get_escalations()
    assert len(tickets) == 1
    assert tickets[0]["reference_id"].startswith("ESC-")
    assert tickets[0]["status"] == "open"




@pytest.mark.asyncio
async def test_normal_conversation_does_not_create_escalation(tmp_path) -> None:
    """Verify normal conversation asking general safety tips does NOT invoke create_escalation."""
    db_file = tmp_path / "test_normal_conv.db"
    store = EscalationStore(db_path=db_file)
    agent_inst = Assistant(user_id="caller_normal_test", store=store)

    async with _llm() as judge, AgentSession(llm=judge) as session:
        await session.start(agent_inst)

        # User asks simple flood safety advice
        result = await session.run(
            user_input="Baadh aane par sabse pehla safety step kya hona chahiye?"
        )

        # The agent should respond with safety guidance in Hindi without invoking create_escalation
        msg = result.expect.next_event().is_message(role="assistant")
        await msg.judge(
            judge,
            intent="""
            The response must provide general flood safety advice in Hindi, such as moving to higher ground or turning off main power switch.
            """,
        )

    # Confirm database has zero tickets created
    tickets = await store.get_escalations()
    assert len(tickets) == 0
