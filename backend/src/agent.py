import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass, field

from dotenv import load_dotenv
from google.protobuf.duration_pb2 import Duration
from livekit import api, rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    RunContext,
    UserInputTranscribedEvent,
    cli,
    function_tool,
    room_io,
    tokenize,
)
from livekit.plugins import deepgram, groq, murf, noise_cancellation, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel

from outbound import optout
from outbound.alerts import DialRequest
from outbound.outcomes import (
    CallRecord,
    Outcome,
    append_record,
    destination_slug,
    mask_phone,
    outcome_from_twirp,
    sip_user,
)
from prompts import (
    INBOUND_PROMPT,
    build_opening_script,
    build_outbound_prompt,
    build_voicemail_script,
)

logger = logging.getLogger("agent")

load_dotenv(".env.local")

# How long to let the phone ring before giving up on it.
RINGING_TIMEOUT = int(os.getenv("OUTBOUND_RINGING_TIMEOUT", "40"))
# Hard ceiling on a single call, so a stuck session cannot bill forever.
MAX_CALL_SECONDS = int(os.getenv("OUTBOUND_MAX_CALL_SECONDS", "300"))
# Silence after the opening that we treat as "a machine picked this up".
VOICEMAIL_SILENCE = float(os.getenv("OUTBOUND_VOICEMAIL_SILENCE", "8"))


class Assistant(Agent):
    """Inbound. Someone in trouble dialled the helpline and we answered."""

    def __init__(self) -> None:
        super().__init__(instructions=INBOUND_PROMPT)


@dataclass
class CallState:
    """What we know about an outbound call while it is still happening."""

    dial: DialRequest
    room: str
    started_at: float = field(default_factory=time.monotonic)
    answered: bool = False
    heard_user: bool = False
    alert_delivered: bool = False
    welfare: dict = field(default_factory=dict)
    outcome: Outcome | None = None
    notes: str = ""
    finished: bool = False

    @property
    def duration(self) -> float:
        return round(time.monotonic() - self.started_at, 1)


class OutboundAlertAgent(Agent):
    """Outbound. We dialled them, and they did not ask us to."""

    def __init__(self, ctx: JobContext, state: CallState) -> None:
        dial = state.dial
        super().__init__(
            instructions=build_outbound_prompt(
                dial.alert, dial.recipient, dial.window, dial.recipient.attempt
            )
        )
        self._ctx = ctx
        self._state = state

    @function_tool
    async def record_do_not_call(self, context: RunContext, reason: str = "") -> str:
        """Remove this number from the alert register, permanently.

        Call this the moment the person asks not to be called again, or says
        this is the wrong number. Never argue with them first.

        Args:
            reason: What they said, in a few words, e.g. "asked not to be called"
                or "wrong number".
        """
        phone = self._state.dial.phone_number
        optout.add(phone, reason=reason or "requested on call", source="agent")
        logger.info("do-not-call recorded for %s (%s)", mask_phone(phone), reason)
        self._state.notes = reason

        handle = context.session.say(
            "ठीक है, मैंने आपका नंबर सूची से हटा दिया है। "
            "अब आपको ऐसी कॉल नहीं आएगी। किसी भी आपात स्थिति में एक सौ बारह पर "
            "फ़ोन कीजिए। धन्यवाद।",
            allow_interruptions=False,
        )
        await handle.wait_for_playout()
        await finish_call(self._ctx, self._state, Outcome.OPTED_OUT)
        return "number removed from the register and the call has ended"

    @function_tool
    async def log_welfare_check(
        self,
        context: RunContext,
        everyone_safe: bool,
        people_at_home: int = 0,
        needs_rescue: bool = False,
        vulnerable_people: str = "",
        has_food_and_water: bool = True,
        notes: str = "",
    ) -> str:
        """Record what this household told you, for the district response team.

        Call this once you know whether they are safe and roughly how many
        people are there, even if some answers are missing.

        Args:
            everyone_safe: True if nobody is hurt or in immediate danger.
            people_at_home: How many people are at the house right now.
            needs_rescue: True if they cannot move to safety on their own.
            vulnerable_people: Children, elderly, disabled, pregnant or ill
                people mentioned, in a few words.
            has_food_and_water: True if they have drinking water and food.
            notes: Anything else the response team should know.
        """
        self._state.welfare = {
            "everyone_safe": everyone_safe,
            "people_at_home": people_at_home,
            "needs_rescue": needs_rescue,
            "vulnerable_people": vulnerable_people,
            "has_food_and_water": has_food_and_water,
            "notes": notes,
        }
        self._state.alert_delivered = True
        logger.info("welfare check logged: %s", self._state.welfare)

        if needs_rescue or not everyone_safe:
            return (
                "logged, and flagged for the local response team. Tell them help "
                "is being informed, and that they should also dial one one two."
            )
        return "logged for the district response team"

    @function_tool
    async def end_call(self, context: RunContext, closing_line: str) -> str:
        """End the call after the alert has landed.

        Args:
            closing_line: The exact short Hindi sentence to say before hanging
                up, e.g. a thank you and a reminder to keep the phone charged.
        """
        handle = context.session.say(closing_line, allow_interruptions=False)
        await handle.wait_for_playout()
        await finish_call(self._ctx, self._state, Outcome.COMPLETED)
        return "call ended"


async def finish_call(ctx: JobContext, state: CallState, outcome: Outcome) -> None:
    """Write the outcome exactly once, then drop the line.

    Both the dialer and the response team read the call log, so this is the only
    place an outbound call is allowed to conclude.
    """
    if state.finished:
        return
    state.finished = True
    state.outcome = outcome

    dial = state.dial
    append_record(
        CallRecord(
            call_id=dial.call_id,
            room=state.room,
            phone=dial.phone_number,
            alert=dial.alert_key,
            severity=dial.alert.severity.value,
            attempt=dial.recipient.attempt,
            outcome=outcome.value,
            answered=state.answered,
            alert_delivered=state.alert_delivered,
            duration_seconds=state.duration,
            name=dial.recipient.name,
            district=dial.recipient.district,
            village=dial.recipient.village,
            welfare=state.welfare,
            notes=state.notes,
        )
    )
    logger.info(
        "call finished: %s outcome=%s delivered=%s duration=%ss",
        mask_phone(dial.phone_number),
        outcome.value,
        state.alert_delivered,
        state.duration,
    )
    await ctx.delete_room()


def parse_dial_request(raw_metadata: str | None) -> DialRequest | None:
    """Read the job metadata, or return None for an ordinary inbound session.

    A browser session arrives with empty metadata. Anything with a phone number
    in it is us placing a call.
    """
    if not raw_metadata or not raw_metadata.strip():
        return None
    try:
        payload = json.loads(raw_metadata)
    except json.JSONDecodeError:
        logger.warning("job metadata is not JSON, treating this as an inbound session")
        return None
    if not isinstance(payload, dict) or not payload.get("phone_number"):
        return None
    return DialRequest.from_dict(payload)


server = AgentServer()


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


server.setup_fnc = prewarm


def build_session(ctx: JobContext) -> AgentSession:
    """The voice pipeline, identical in both directions.

    Murf Falcon for the voice, Deepgram for the ears, Groq for the thinking.
    The only thing that changes between inbound and outbound is what we say.
    """
    return AgentSession(
        # Speech-to-text (STT) is your agent's ears, turning the user's speech into text that the LLM can understand
        # See all available models at https://docs.livekit.io/agents/models/stt/
        stt=deepgram.STT(model="nova-3", language="multi"),
        # A Large Language Model (LLM) is your agent's brain, processing user input and generating a response
        # See all available models at https://docs.livekit.io/agents/models/llm/
        llm=groq.LLM(
            model="llama-3.3-70b-versatile",
        ),
        # Text-to-speech (TTS) is your agent's voice, turning the LLM's text into speech that the user can hear
        # See all available models as well as voice selections at https://docs.livekit.io/agents/models/tts/
        tts=murf.TTS(
            # Hindi (India) Falcon 2 voice. Other options: hi-IN-khyati,
            # hi-IN-sunaina, hi-IN-aman, hi-IN-karan, hi-IN-samar
            voice="hi-IN-anisha",
            style="Conversation",
            tokenizer=tokenize.basic.SentenceTokenizer(min_sentence_len=2),
            text_pacing=True,
        ),
        # VAD and turn detection are used to determine when the user is speaking and when the agent should respond
        # See more at https://docs.livekit.io/agents/build/turns
        turn_detection=MultilingualModel(),
        vad=ctx.proc.userdata["vad"],
        # allow the LLM to generate a response while waiting for the end of turn
        # See more at https://docs.livekit.io/agents/build/audio/#preemptive-generation
        preemptive_generation=True,
    )


def room_options() -> room_io.RoomOptions:
    return room_io.RoomOptions(
        audio_input=room_io.AudioInputOptions(
            noise_cancellation=lambda params: (
                noise_cancellation.BVCTelephony()
                if params.participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP
                else noise_cancellation.BVC()
            ),
        ),
    )


@server.rtc_session(agent_name="rakshak")
async def my_agent(ctx: JobContext):
    # Logging setup
    # Add any other context you want in all log entries here
    ctx.log_context_fields = {
        "room": ctx.room.name,
    }

    dial = parse_dial_request(ctx.job.metadata)
    if dial is None:
        await run_inbound(ctx)
    else:
        await run_outbound(ctx, dial)


async def run_inbound(ctx: JobContext) -> None:
    """Day 5's flow, unchanged: wait in the room and greet whoever shows up."""
    session = build_session(ctx)

    await session.start(
        agent=Assistant(),
        room=ctx.room,
        room_options=room_options(),
    )

    # Join the room and connect to the user
    await ctx.connect()

    # Greet the caller first in Hindi so the conversation starts immediately
    await session.generate_reply(
        instructions=(
            "Greet the caller in Hindi. Say you are Rakshak, the emergency help "
            "assistant, and ask them calmly what has happened and where they are. "
            "Keep it to two short sentences."
        )
    )


async def run_outbound(ctx: JobContext, dial: DialRequest) -> None:
    """Place the call, open it honestly, and record how it ended."""
    phone = dial.phone_number
    trunk_id = dial.trunk_id or os.getenv("SIP_OUTBOUND_TRUNK_ID", "")
    state = CallState(dial=dial, room=ctx.room.name)

    ctx.log_context_fields["phone"] = mask_phone(phone)
    ctx.log_context_fields["alert"] = dial.alert_key

    if not trunk_id:
        logger.error(
            "no SIP trunk configured. Run scripts/setup_outbound_trunk.py and put "
            "the returned ID in SIP_OUTBOUND_TRUNK_ID."
        )
        await finish_call(ctx, state, Outcome.TRUNK_ERROR)
        return

    # Defence in depth. The dialer checks the register too, but this is the last
    # gate before a phone actually rings.
    if optout.is_opted_out(phone):
        logger.warning(
            "refusing to dial %s: on the do-not-call register", mask_phone(phone)
        )
        state.notes = "on the do-not-call register"
        await finish_call(ctx, state, Outcome.OPTED_OUT)
        return

    await ctx.connect()

    session = build_session(ctx)
    agent = OutboundAlertAgent(ctx, state)
    # Start warming the pipeline while the phone is still ringing, so the
    # opening begins the instant they say hello.
    session_started = asyncio.create_task(
        session.start(agent=agent, room=ctx.room, room_options=room_options())
    )

    identity = f"caller-{destination_slug(phone)}"

    # LiveKit wants a phone number or a bare SIP user and rejects a full
    # `sip:user@host` URI outright - which is the form every SIP provider hands
    # you, so accept it and reduce it here rather than making the caller do it.
    call_to = sip_user(phone)

    try:
        await ctx.api.sip.create_sip_participant(
            api.CreateSIPParticipantRequest(
                room_name=ctx.room.name,
                sip_trunk_id=trunk_id,
                sip_call_to=call_to,
                participant_identity=identity,
                participant_name=dial.recipient.name or "Household",
                wait_until_answered=True,
                ringing_timeout=Duration(seconds=RINGING_TIMEOUT),
                max_call_duration=Duration(seconds=MAX_CALL_SECONDS),
            )
        )
    except api.TwirpError as err:
        outcome, code, status = outcome_from_twirp(err)
        logger.info("call not connected: %s (SIP %s %s)", outcome.value, code, status)
        state.notes = status
        session_started.cancel()
        await finish_call(ctx, state, outcome)
        return
    except Exception:
        logger.exception("could not place the call")
        session_started.cancel()
        await finish_call(ctx, state, Outcome.FAILED)
        return

    state.answered = True
    logger.info("answered by %s", mask_phone(phone))

    # They picked up. From here, hanging up is an outcome rather than an error.
    # The event handler is synchronous, so the write it triggers has to be held
    # onto or the garbage collector can cancel it mid-flight.
    pending: set[asyncio.Task] = set()

    def on_participant_disconnected(participant: rtc.RemoteParticipant) -> None:
        if participant.identity != identity or state.finished:
            return
        outcome = Outcome.COMPLETED if state.alert_delivered else Outcome.ABANDONED
        task = asyncio.create_task(finish_call(ctx, state, outcome))
        pending.add(task)
        task.add_done_callback(pending.discard)

    def on_transcript(event: UserInputTranscribedEvent) -> None:
        if event.transcript.strip():
            state.heard_user = True

    ctx.room.on("participant_disconnected", on_participant_disconnected)
    session.on("user_input_transcribed", on_transcript)

    await ctx.wait_for_participant(identity=identity)
    await session_started

    # The opening is spoken, not generated. Who is calling, why this household,
    # and how to make it stop have to be said the same way every single time.
    opening = build_opening_script(
        dial.alert, dial.recipient, dial.window, dial.recipient.attempt
    )
    handle = session.say(opening, allow_interruptions=True)
    await handle.wait_for_playout()

    if state.finished:
        return  # they hung up somewhere in the opening

    # Interruptions are allowed, because talking over a frightened person to
    # finish a script is worse than losing the script. The cost is that an
    # interrupted opening may not have landed, so it does not count as delivered
    # until the agent gets the alert out again or logs a welfare check.
    state.alert_delivered = not handle.interrupted

    # Nobody has made a sound through the whole opening. Either a machine took
    # the call or the phone is face-down in a pocket, and both are better served
    # by a short recorded message than by a question nobody will answer.
    if not state.heard_user:
        await asyncio.sleep(VOICEMAIL_SILENCE)

    if state.finished:
        return

    if not state.heard_user:
        logger.info("no speech from %s, leaving a message", mask_phone(phone))
        voicemail = session.say(
            build_voicemail_script(dial.alert, dial.recipient, dial.window),
            allow_interruptions=True,
        )
        await voicemail.wait_for_playout()
        # A real person who finally spoke up during the message gets the
        # conversation instead of a dial tone.
        if state.heard_user:
            state.notes = "silent through the opening, then answered"
        else:
            await finish_call(ctx, state, Outcome.VOICEMAIL)
            return

    # From here the conversation belongs to the agent. Turn detection already
    # generates a reply the moment they speak, so there is deliberately no
    # generate_reply here - a second one would talk over the first. The call
    # ends when the agent calls end_call, or when they hang up.


if __name__ == "__main__":
    cli.run_app(server)
