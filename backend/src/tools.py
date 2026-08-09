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
