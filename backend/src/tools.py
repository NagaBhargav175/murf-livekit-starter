"""The functions Rakshak calls to read and write caller memory.

These docstrings are not documentation for us — they are the contract the model
reads before deciding to call anything, so they are written to be obeyed rather
than admired. The consent rule in particular is stated here *and* enforced in
:mod:`memory`, because a rule that only lives in prose is a rule that holds until
the first caller who argues.

Note there is no tool for saving without asking. The absence is the design: the
model cannot reach a code path that writes silently.
"""

from __future__ import annotations

import logging

from livekit.agents import function_tool

from memory import ConsentError, SessionMemory

logger = logging.getLogger("agent.tools")


def build_memory_tools(memory: SessionMemory) -> list:
    """Bind the three memory tools to one caller for the length of one call.

    Returned as a list rather than declared as methods on the Agent so a session
    with no store — the test suite, or a run before the database exists — simply
    has no memory tools, instead of tools that fail when called.
    """

    @function_tool
    async def recall_caller() -> str:
        """Look up what this caller told you on an earlier call.

        Call this once, immediately, at the very start of every single call,
        before you say anything to the caller. It is the only way to know who
        they are — you are never told in advance.

        If it returns a record, greet them by name and refer to what you already
        know, so they do not have to repeat it. If it says they are new, greet
        them normally and do not mention having looked.
        """
        record = await memory.recall()
        if record is None:
            logger.info("no record for %s", memory.user_id)
            return (
                "No record found. This is a new caller. Greet them normally and "
                "do not mention that you checked."
            )
        logger.info("recalled %s", memory.user_id)
        return record.summary_for_agent()

    @function_tool
    async def remember_caller(
        caller_agreed: bool,
        name: str | None = None,
        location: str | None = None,
        household_size: str | None = None,
        mobility_needs: str | None = None,
        last_check_in: str | None = None,
    ) -> str:
        """Save what you have learned about this caller, so the next call is faster.

        You must ask the caller first, in Hindi, and hear them agree. Tell them
        plainly what you want to keep. Only then call this.

        Never save anything medical: no injury, no illness, no condition, no
        medicine. Mobility needs means only who cannot walk out without help.

        Args:
            caller_agreed: True only if the caller has said yes, in this call, in
                their own words. Never set this to True because you think they
                would probably agree, or because they agreed on an earlier call.
                If they have not agreed, do not call this tool at all.
            name: What they want to be called.
            location: Village or area, district, and the nearest landmark.
            household_size: How many people are with them, in words.
            mobility_needs: Who among them cannot move without help — elderly,
                disabled, injured, pregnant. Who, not what is wrong with them.
            last_check_in: One short line on what this call was about.
        """
        if not caller_agreed:
            memory.decline()
            logger.info("save refused, consent not given for %s", memory.user_id)
            return (
                "Nothing was saved, because the caller has not agreed. Do not ask "
                "again on this call. Continue helping them as normal."
            )

        try:
            record = await memory.remember(
                name=name,
                facts={
                    "location": location,
                    "household_size": household_size,
                    "mobility_needs": mobility_needs,
                    "last_check_in": last_check_in,
                },
            )
        except ConsentError:
            logger.warning("save blocked by opt-out latch for %s", memory.user_id)
            return (
                "Nothing was saved. This caller already refused to be remembered "
                "on this call, and that decision stands. Do not ask again."
            )
        except Exception:
            logger.exception("save failed for %s", memory.user_id)
            # The caller must not be told a promise was kept when it was not.
            return (
                "Saving failed. Tell the caller you could not keep their details "
                "this time, and carry on helping them."
            )

        kept = ", ".join(sorted(record.facts)) or "nothing yet"
        return f"Saved. Stored for next time: {kept}. Confirm this to the caller in one short line."

    @function_tool
    async def forget_caller() -> str:
        """Delete everything saved about this caller, permanently.

        Call this the moment they ask to be forgotten, or say they do not want to
        be remembered — even if you have not saved anything yet, because it also
        stops anything being saved for the rest of this call. Do not argue, do
        not ask why, do not ask them to confirm. Then tell them it is done.
        """
        deleted = await memory.forget()
        logger.info("forget for %s (had record: %s)", memory.user_id, deleted)
        return (
            "Deleted. Nothing is stored about this caller any more, and nothing "
            "further will be saved on this call. Tell them plainly that it is "
            "done, then carry on helping them."
        )

    return [recall_caller, remember_caller, forget_caller]


def build_escalation_tools(user_id: str, escalation_store) -> list:
    """Bind the create_escalation tool to the active caller session."""

    @function_tool
    async def create_escalation(
        caller_agreed: bool,
        reason_for_escalation: str,
        situation_summary: str,
        caller_name: str | None = None,
        caller_location: str | None = None,
        contact_number: str | None = None,
        checked_actions: str | None = None,
        urgency: str = "high",
        language: str = "Hindi",
        preferred_followup: str = "Phone Call",
    ) -> str:
        """Create an official human escalation ticket for disaster control & emergency services.

        CALL THIS WHEN:
        1. Caller asks for a medical diagnosis, medication dose, or describes a red-flag medical condition/severe injury.
        2. Caller is trapped, injured, requires official rescue team dispatch, asks for casualty/rescue status, or needs a decision an AI cannot make.
        3. Caller explicitly asks to talk to a human officer or escalate their emergency.

        CRITICAL CONSENT RULE:
        You MUST ask the caller for permission BEFORE calling this function ("क्या मैं आपकी यह जानकारी आपदा नियंत्रण टीम को भेज दूँ?").
        Only call this tool if caller_agreed is True. If caller_agreed is False, DO NOT call this tool.

        Args:
            caller_agreed: Set to True ONLY if the caller explicitly agreed to have their details shared for human escalation.
            reason_for_escalation: The reason human intervention is required (e.g. "Medical emergency diagnosis requested", "Trapped caller requiring rescue team dispatch").
            situation_summary: Short, useful summary of who needs help, what happened, and what the agent already checked. Do NOT include passwords, OTPs, PINs, bank details, or Aadhaar numbers.
            caller_name: Caller's name if provided.
            caller_location: District, village, area, or landmark.
            contact_number: Caller's phone number or contact info.
            checked_actions: Disaster safety instructions already given to caller (e.g. "Instructed to stay on high floor and call 112").
            urgency: Urgency level - "low", "medium", "high", or "emergency".
            language: Caller's spoken language (default "Hindi").
            preferred_followup: Preferred follow-up method ("Phone Call", "SMS", "WhatsApp").
        """
        if not caller_agreed:
            logger.info("Escalation request denied: caller did not consent")
            return (
                "Escalation request NOT created because the caller declined consent. "
                "Do not create an escalation. Inform the caller politely that their details "
                "were not shared, and urge them to dial 112 or 108 directly for official help."
            )

        try:
            record = await escalation_store.create_or_update(
                user_id=user_id,
                caller_name=caller_name,
                caller_location=caller_location,
                contact_number=contact_number,
                reason=reason_for_escalation,
                summary=situation_summary,
                checked_actions=checked_actions,
                urgency=urgency,
                language=language,
                preferred_followup=preferred_followup,
            )
            return (
                f"SUCCESS: Human escalation ticket created! Reference ID: {record.reference_id}. "
                f"Status: {record.status.upper()}, Urgency: {record.urgency.upper()}.\n"
                f"INSTRUCTION FOR SPOKEN RESPONSE TO CALLER:\n"
                f"Tell the caller in Hindi:\n"
                f"1. Their report has been sent to the disaster control team for human follow-up.\n"
                f"2. Give them their exact Reference ID: {record.reference_id}.\n"
                f"3. Explain clearly that human officers will review it and follow up via {record.preferred_followup}.\n"
                f"4. Remind them that if danger is immediate, they should also call 112 or 108 directly right now."
            )
        except Exception as err:
            logger.exception("Failed to create escalation ticket: %s", err)
            return (
                "Failed to create escalation ticket due to a system error. "
                "Urge the caller in Hindi to dial 112 or 1078 directly right now."
            )

    return [create_escalation]
