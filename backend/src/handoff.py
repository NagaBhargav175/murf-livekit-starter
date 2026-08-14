"""Day 9 — Sharan, the shelter specialist, and the road between him and Rakshak.

Rakshak is a generalist: she triages, she gives safety steps, she remembers
people, she raises human help tickets. Sharan does one thing. He knows where the
relief camp is and what the weather between here and there is doing, and when the
call stops being about that he gives it straight back.

The split is not cosmetic. ``lookup_district_disaster_info`` moved out of
Rakshak's toolset entirely and lives here, so she *cannot* answer a shelter
question without handing off. A handoff the main agent could route around is a
handoff that stops happening the first time the model is in a hurry.

Three things travel across the handoff so the caller never repeats themselves:
the conversation so far (``chat_ctx``), the district — from the tool call or from
Day 4's memory record — and one line of what Rakshak has already established.

Nothing here imports ``agent``. Handing the call *back* needs Rakshak, and an
import in that direction would be a cycle, so :class:`CallContext` carries a
factory that ``agent.py`` fills in instead.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass

from livekit import rtc
from livekit.agents import (
    Agent,
    AgentSession,
    RunContext,
    function_tool,
    get_job_context,
    tokenize,
)
from livekit.agents.llm import ChatContext
from livekit.plugins import murf

from disaster_tool import lookup_district_disaster_info
from memory import SessionMemory
from prompt import (
    SHELTER_SPECIALIST_PROMPT,
    SPECIALIST_INTRO_LINE,
    specialist_arrival_instructions,
)

logger = logging.getLogger("agent.handoff")

# Machine-readable names for whoever currently holds the line. The frontend keys
# its label off these; the Hindi it shows belongs to the frontend, not here.
RAKSHAK = "rakshak"
SHARAN = "sharan"

# Rakshak is hi-IN-anisha. Sharan is a different Falcon voice on purpose: the
# caller is frightened and half-listening, and a change of voice says "you are
# talking to someone else now" faster than any sentence can.
SPECIALIST_VOICE = "hi-IN-karan"


def build_specialist_tts() -> murf.TTS | None:
    """Sharan's voice, or None if there is nowhere to speak it.

    Gated on being inside a job, not on the API key. The Murf plugin opens its
    websocket from the job's shared http session, so building one in a test —
    which has a key, from .env.local, but no job — leaves an unretrieved task
    exception behind and no voice either way. Outside a job there is no audio
    output to speak into, so there is nothing to build.
    """
    try:
        get_job_context()
    except RuntimeError:
        logger.debug("not inside a job, the specialist gets no voice of his own")
        return None

    if not os.getenv("MURF_API_KEY"):
        logger.warning(
            "no MURF_API_KEY, the specialist will speak in the session voice"
        )
        return None
    try:
        return murf.TTS(
            voice=SPECIALIST_VOICE,
            style="Conversation",
            tokenizer=tokenize.basic.SentenceTokenizer(min_sentence_len=2),
            text_pacing=True,
        )
    except Exception:
        # A voice we could not build is not worth dropping an emergency call
        # over. Sharan speaks in Rakshak's voice instead, which is worse than the
        # design and much better than no specialist.
        logger.exception(
            "could not build the specialist voice, using the session voice"
        )
        return None


@dataclass
class CallContext:
    """What both agents need to know about the caller, built once per call.

    Passed from agent to agent across a handoff, which is what lets the
    specialist use a district Rakshak already had instead of asking for it.
    """

    user_id: str
    memory: SessionMemory | None = None
    room: rtc.Room | None = None
    # Set by agent.py. Given the conversation so far, returns Rakshak, ready to
    # take the call back. A factory rather than an import, to keep this module
    # from depending on the module that depends on it.
    main_agent: Callable[[ChatContext], Agent] | None = None

    async def remembered_district(self) -> str | None:
        """The caller's saved location, if Day 4 has one and they agreed to it."""
        if self.memory is None:
            return None
        try:
            record = await self.memory.recall()
        except Exception:
            logger.exception("could not read the caller's saved location")
            return None
        if record is None:
            return None
        return record.facts.get("location")


async def announce_active_agent(call: CallContext, who: str) -> None:
    """Publish who holds the line, so the caller's screen can say so.

    The status badge is otherwise a lie during a handoff: it is hard-coded to a
    name, and it would go on claiming Rakshak is speaking while Sharan speaks.
    """
    if call.room is None:
        return
    try:
        await call.room.local_participant.set_attributes({"active_agent": who})
    except Exception:
        logger.exception("could not publish the active agent")


def speak_fixed_line(session: AgentSession, line: str) -> None:
    """Say an exact sentence, or say nothing and carry on.

    Only ever called from the *incoming* agent's on_enter, and that restriction
    is the whole point. Speaking from a tool — on the agent being handed away
    from — looks harmless and is not: returning an Agent makes the framework
    drain that activity, ``_pause_scheduling_task`` sets ``_scheduling_paused``
    before it waits for the queued speech, and while that flag is up
    ``on_end_of_turn`` throws the caller's transcript away without adding it to
    any chat context. Every second of a line spoken on the way out is a second
    the caller is talking to nobody. On this helpline the sentence they lose is
    "पिता जी को साँस नहीं आ रही".

    So the announcement before a handoff is the model's own, spoken in the same
    turn as the tool call and therefore before any of that begins. Both prompts
    instruct it and quote the wording. This helper is for the far side.
    """
    # A text-only session has nothing to say it with — that is the routing
    # suite, where a silent handoff is the right handoff. Checked rather than
    # caught, because say() does not refuse this case, it queues a speech task
    # that has no voice to come out of.
    if session.output.audio is None or not session.output.audio_enabled:
        logger.debug("text-only session, not speaking the handoff line")
        return
    try:
        session.say(line)
    except Exception:
        logger.debug("could not speak the handoff line", exc_info=True)


class ShelterSpecialist(Agent):
    """Sharan. Knows where to go and what it is like on the way. Nothing else."""

    def __init__(
        self,
        call: CallContext,
        *,
        district: str | None = None,
        caller_situation: str | None = None,
        chat_ctx: ChatContext | None = None,
    ) -> None:
        self._call = call
        self._district = district
        self._caller_situation = caller_situation

        # Only the lookup. No memory tools, no escalation tool — the limits in
        # his prompt are backed by a toolset that cannot reach past them.
        overrides = {}
        tts = build_specialist_tts()
        if tts is not None:
            overrides["tts"] = tts

        super().__init__(
            instructions=SHELTER_SPECIALIST_PROMPT,
            chat_ctx=chat_ctx,
            tools=[lookup_district_disaster_info],
            **overrides,
        )

    async def on_enter(self) -> None:
        await announce_active_agent(self._call, SHARAN)
        logger.info(
            "specialist took the call (district=%s)", self._district or "unknown"
        )
        # Introduce himself in his own voice, then get straight on with the
        # question he was handed — no second round of "where are you".
        speak_fixed_line(self.session, SPECIALIST_INTRO_LINE)
        await self.session.generate_reply(
            instructions=specialist_arrival_instructions(
                self._district, self._caller_situation
            )
        )

    @function_tool
    async def return_to_rakshak(self, context: RunContext, reason: str) -> Agent | str:
        """Give the call back to Rakshak, the main helpline assistant.

        Call this as soon as the caller needs anything that is not a shelter
        address or the live weather in their district. Do not attempt the other
        thing first.

        Use it when the shelter question is finished and they have moved on, and
        use it immediately for anything medical, anyone trapped or needing a
        rescue team, anyone asking to be remembered or forgotten, anyone asking
        for a human officer, and any change of subject at all.

        Args:
            reason: One short line on why the call is going back, and anything
                you found out that Rakshak should know — the district you looked
                up, the shelter you gave them, what they asked for next.
        """
        if self._call.main_agent is None:
            logger.error("no way back to the main agent was configured")
            return (
                "The main assistant could not be reached, so the call stays with "
                "you. Tell the caller plainly that you cannot pass them back "
                "right now, and that for anything medical or a rescue they must "
                "call एक एक दो or एक शून्य आठ straight away. Then keep helping "
                "them with shelters only."
            )

        try:
            main = self._call.main_agent(self.chat_ctx.copy(exclude_instructions=True))
        except Exception:
            logger.exception("could not rebuild the main agent")
            return (
                "The main assistant could not be reached, so the call stays with "
                "you. Tell the caller plainly that you cannot pass them back "
                "right now, and that for anything medical or a rescue they must "
                "call एक एक दो or एक शून्य आठ straight away."
            )

        # No line spoken here — his prompt has him say it in his own turn before
        # calling this, which is before the drain begins and before the caller
        # stops being heard. See speak_fixed_line.
        logger.info("specialist handing back to the main agent: %s", reason)
        return main


def build_transfer_tool(call: CallContext):
    """Rakshak's one handoff tool, bound to this call.

    A closure rather than a method, to match how the memory and escalation tools
    on this agent are already built, and so the caller's memory record is in
    scope when the district needs filling in.
    """

    @function_tool
    async def transfer_to_shelter_specialist(
        context: RunContext,
        caller_situation: str,
        district: str | None = None,
    ) -> Agent | str:
        """Hand the call to Sharan, the shelter information specialist.

        He is the only one who can look up relief shelters and live district
        weather. You cannot. Call this when the caller asks:

        - where the nearest relief shelter, camp or safe building is, what its
          address is, whether it is open, or whether it has room;
        - what the rain, wind, heat, flood alert or storm warning in their
          district is right now;
        - what the conditions are on the way to a shelter.

        Do NOT call this for anything else. Triage questions, immediate safety
        steps, anything medical, remembering or forgetting a caller, raising a
        human help ticket, and a frightened caller who wants to talk all stay
        with you. Sharan will refuse them and send the call straight back.

        If someone is in danger this minute, give them the safety step first,
        then hand off.

        Args:
            caller_situation: One line on what you have established so far —
                what has happened, who is with them, what they are asking for.
                This is what stops Sharan making them tell it all again.
            district: The caller's district or city, if you know it. Pass what
                recall_caller gave you rather than asking them again. Leave it
                out only if you genuinely do not know.
        """
        resolved = district or await call.remembered_district()

        try:
            specialist = ShelterSpecialist(
                call,
                district=resolved,
                caller_situation=caller_situation,
                # He inherits the conversation, not Rakshak's instructions — his
                # own limits are narrower and hers would widen them back out.
                chat_ctx=context.session.current_agent.chat_ctx.copy(
                    exclude_instructions=True
                ),
            )
        except Exception:
            # The caller must not be left waiting for a specialist who is never
            # coming. Rakshak keeps the call and says so.
            logger.exception("the shelter specialist could not be started")
            return (
                "HANDOFF FAILED. The shelter specialist could not be reached, so "
                "the call stays with you. Do not try to answer the shelter or "
                "weather question yourself — you have no lookup and you must not "
                "invent an address. Tell the caller plainly in Hindi that you "
                "cannot check shelters right now, give them the disaster helpline "
                "एक शून्य सात आठ, and carry on helping them with everything else."
            )

        # No line spoken here either. Rakshak announces the handoff in the same
        # turn she calls this tool, which is before the framework starts draining
        # her activity and going deaf. See speak_fixed_line.
        logger.info(
            "handing off to the shelter specialist (district=%s)",
            resolved or "unknown",
        )
        return specialist

    return transfer_to_shelter_specialist
