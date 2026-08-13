import asyncio
import logging
import re

from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    UserStateChangedEvent,
    cli,
    inference,
    room_io,
    tokenize,
)
from livekit.plugins import deepgram, murf, noise_cancellation, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel

from analytics import CallAnalyticsStore, CallOutcomeTracker
from disaster_tool import lookup_district_disaster_info
from escalation import EscalationStore
from memory import CallerMemory, SessionMemory
from prompt import (
    GREETING_INSTRUCTIONS,
    SILENCE_NUDGES,
    SILENCE_SIGN_OFF,
    SYSTEM_PROMPT,
)
from tools import build_escalation_tools, build_memory_tools

logger = logging.getLogger("agent")

# Seconds to wait after a nudge before escalating to the next one.
SILENCE_FOLLOW_UP_DELAY = 15.0

load_dotenv(".env.local")

# Track: Disaster Response — #VoiceForBharat
# The persona, guardrails and escalation script live in prompt.py.

escalation_store = EscalationStore()
analytics_store = CallAnalyticsStore()


class Assistant(Agent):
    """Rakshak.

    ``memory`` is optional so the agent can still be constructed without a
    caller — the persona tests do exactly that. With no store there are no memory
    tools at all, which is safer than tools that exist but fail when called.
    """

    def __init__(
        self,
        memory: SessionMemory | None = None,
        user_id: str = "caller_anonymous",
        store: EscalationStore | None = None,
    ) -> None:
        tools = build_memory_tools(memory) if memory is not None else []
        tools.append(lookup_district_disaster_info)
        esc_store = store or escalation_store
        tools.extend(
            build_escalation_tools(user_id=user_id, escalation_store=esc_store)
        )
        super().__init__(
            instructions=SYSTEM_PROMPT,
            tools=tools,
        )


class SilenceGuard:
    """Check on a caller who has gone quiet, then close the call politely.

    The session's own ``user_away_timeout`` fires once when the caller first falls
    silent and does not fire again until they speak, so it can only ever give us
    the first nudge. Everything after that runs on this timer chain, which any
    real speech cancels — a caller who answers the first nudge gets a fresh pair
    of chances the next time they go quiet.
    """

    def __init__(self, session: AgentSession, ctx: JobContext) -> None:
        self._session = session
        self._ctx = ctx
        self._task: asyncio.Task | None = None

    def attach(self) -> None:
        self._session.on("user_state_changed", self._on_user_state)

    def _on_user_state(self, ev: UserStateChangedEvent) -> None:
        if ev.new_state == "speaking":
            self._cancel()
        elif ev.new_state == "away":
            self._start()

    def _start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._check_in())

    def _cancel(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = None

    async def _check_in(self) -> None:
        try:
            for nudge in SILENCE_NUDGES:
                await self._session.say(nudge).wait_for_playout()
                await asyncio.sleep(SILENCE_FOLLOW_UP_DELAY)

            await self._session.say(SILENCE_SIGN_OFF).wait_for_playout()
            logger.info("caller silent through two re-prompts, closing the call")
            self._ctx.shutdown(reason="caller silent after two re-prompts")
        except asyncio.CancelledError:
            logger.debug("caller spoke again, silence guard reset")
            raise
        except RuntimeError:
            # The caller hung up while we were waiting between nudges, so the
            # session closed underneath us and say() has nothing to speak into.
            logger.debug("session closed before the silence check-in finished")


server = AgentServer()

# One store per worker process. Each operation opens its own short-lived
# connection, so this holds configuration rather than a live handle.
caller_store = CallerMemory()

# The token endpoint mints identities of the form caller_<32 hex>. Anything else
# — a sandbox token, a hand-rolled client — is not a stable identity we minted,
# and the old starter format drew from a pool of ten thousand, so two unrelated
# browsers could collide onto one record. A caller reading back someone else's
# household is a worse failure than a caller not being remembered, so memory
# stays off unless the identity is one of ours.
CALLER_ID_PATTERN = re.compile(r"^caller_[0-9a-f]{32}$")

# A participant is already in the room by the time the job is dispatched, so this
# should return at once. The bound is only here so a stuck join cannot hold the
# call open with nobody hearing anything.
PARTICIPANT_WAIT_TIMEOUT = 10.0


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


async def wait_for_caller(ctx: JobContext) -> rtc.RemoteParticipant | None:
    """The caller, once they are in the room, or None if they never arrive.

    Resolved once and shared: both the memory lookup and the Day 8 call record
    need this participant, and waiting for them twice would mean two timeouts on
    the path where nobody joins.
    """
    try:
        return await asyncio.wait_for(
            ctx.wait_for_participant(), timeout=PARTICIPANT_WAIT_TIMEOUT
        )
    except (TimeoutError, asyncio.TimeoutError):
        logger.warning("no participant joined in time")
        return None


def channel_of(participant: rtc.RemoteParticipant | None) -> str:
    """Which door the call came in through — a phone line, or the browser."""
    if participant is None:
        return "unknown"
    if participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP:
        return "sip"
    return "browser"


def open_caller_memory(
    participant: rtc.RemoteParticipant | None,
) -> SessionMemory | None:
    """Warm this caller's record up before the greeting.

    Returns None when we cannot safely identify them, in which case the call runs
    with no memory tools — Rakshak simply treats them as new.
    """
    if participant is None:
        return None

    identity = participant.identity
    if not CALLER_ID_PATTERN.match(identity):
        logger.info(
            "identity %r is not a minted caller id, running without memory", identity
        )
        return None

    memory = SessionMemory(caller_store, identity)
    # Kick the lookup off now, so it is finished by the time the model asks for
    # it and the caller hears no gap where the query would have been.
    memory.start_prefetch()
    return memory


server.setup_fnc = prewarm


@server.rtc_session(agent_name="rakshak")
async def my_agent(ctx: JobContext):
    # Logging setup
    # Add any other context you want in all log entries here
    ctx.log_context_fields = {
        "room": ctx.room.name,
    }

    # Set up a voice AI pipeline using Murf Falcon, Gemini, Deepgram, and the LiveKit turn detector
    session = AgentSession(
        # Speech-to-text (STT) is your agent's ears, turning the user's speech into text that the LLM can understand
        # See all available models at https://docs.livekit.io/agents/models/stt/
        stt=deepgram.STT(model="nova-3", language="multi"),
        # A Large Language Model (LLM) is your agent's brain, processing user input and generating a response
        # See all available models at https://docs.livekit.io/agents/models/llm/
        # Routed through LiveKit Cloud inference so it draws on the same
        # credentials as transport. The provider free tiers we tried cap on
        # requests per day (Gemini free tier is twenty), which a single
        # recording session burns through.
        llm=inference.LLM(model="openai/gpt-4.1-mini"),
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
        # Speculating ahead of the caller doubles the request count against
        # per-request quotas, and every discarded guess is a wasted request.
        preemptive_generation=False,
        # A frightened caller pauses to look around, to count people, to think.
        # Interrupting that is worse than waiting, so give them real room before
        # SilenceGuard checks in.
        user_away_timeout=20.0,
    )

    # To use a realtime model instead of a voice pipeline, use the following session setup instead.
    # (Note: This is for the OpenAI Realtime API. For other providers, see https://docs.livekit.io/agents/models/realtime/))
    # 1. Install livekit-agents[openai]
    # 2. Set OPENAI_API_KEY in .env.local
    # 3. Add `from livekit.plugins import openai` to the top of this file
    # 4. Use the following session setup instead of the version above
    # session = AgentSession(
    #     llm=openai.realtime.RealtimeModel(voice="marin")
    # )

    # # Add a virtual avatar to the session, if desired
    # # For other providers, see https://docs.livekit.io/agents/models/avatar/
    # avatar = hedra.AvatarSession(
    #   avatar_id="...",  # See https://docs.livekit.io/agents/models/avatar/plugins/hedra
    # )
    # # Start the avatar and wait for it to join
    # await avatar.start(session, room=ctx.room)

    # Join the room before starting the session. The caller's identity only
    # exists once they are in the room, and the agent has to be built around it:
    # who is calling decides whether there are memory tools at all.
    await ctx.connect()

    participant = await wait_for_caller(ctx)

    try:
        memory = open_caller_memory(participant)
    except Exception:
        # A database problem is not a reason to drop an emergency call. Run the
        # call without memory and let the caller be treated as new.
        logger.exception("caller memory unavailable, continuing without it")
        memory = None

    # Start the session, which initializes the voice pipeline and warms up the models
    user_id = (
        memory.user_id
        if memory is not None
        else (participant.identity if participant is not None else "caller_session")
    )

    # Day 8 — one row per call, judged when the call ends. Attached before the
    # session starts so the greeting turn is already being counted, and wired to
    # the job's own shutdown so a caller who closes the tab is still recorded.
    tracker = CallOutcomeTracker(
        store=analytics_store,
        call_id=ctx.room.name,
        user_id=user_id,
        channel=channel_of(participant),
    )
    await tracker.start()
    tracker.attach(session)
    ctx.add_shutdown_callback(tracker.finish)

    await session.start(
        agent=Assistant(memory=memory, user_id=user_id, store=escalation_store),
        room=ctx.room,
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(
                noise_cancellation=lambda params: (
                    noise_cancellation.BVCTelephony()
                    if params.participant.kind
                    == rtc.ParticipantKind.PARTICIPANT_KIND_SIP
                    else noise_cancellation.BVC()
                ),
            ),
        ),
    )

    # Watch for a caller who stops responding
    SilenceGuard(session, ctx).attach()

    # Greet the caller first in Hindi so the conversation starts immediately.
    # This turn calls recall_caller before speaking, which is how a returning
    # caller gets their name back.
    await session.generate_reply(instructions=GREETING_INSTRUCTIONS)


if __name__ == "__main__":
    cli.run_app(server)
