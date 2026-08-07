import asyncio
import logging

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

from prompt import (
    GREETING_INSTRUCTIONS,
    SILENCE_NUDGES,
    SILENCE_SIGN_OFF,
    SYSTEM_PROMPT,
)

logger = logging.getLogger("agent")

# Seconds to wait after a nudge before escalating to the next one.
SILENCE_FOLLOW_UP_DELAY = 15.0

load_dotenv(".env.local")

# Track: Disaster Response — #VoiceForBharat
# The persona, guardrails and escalation script live in prompt.py.


class Assistant(Agent):
    def __init__(self) -> None:
        super().__init__(instructions=SYSTEM_PROMPT)

    # To add tools, use the @function_tool decorator.
    # Here's an example that adds a simple weather tool.
    # You also have to add `from livekit.agents import function_tool, RunContext` to the top of this file
    # @function_tool
    # async def lookup_weather(self, context: RunContext, location: str):
    #     """Use this tool to look up current weather information in the given location.
    #
    #     If the location is not supported by the weather service, the tool will indicate this. You must tell the user the location's weather is unavailable.
    #
    #     Args:
    #         location: The location to look up weather information for (e.g. city name)
    #     """
    #
    #     logger.info(f"Looking up weather for {location}")
    #
    #     return "sunny with a temperature of 70 degrees."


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


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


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
                text_pacing=True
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

    # Start the session, which initializes the voice pipeline and warms up the models
    await session.start(
        agent=Assistant(),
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

    # Join the room and connect to the user
    await ctx.connect()

    # Greet the caller first in Hindi so the conversation starts immediately
    await session.generate_reply(instructions=GREETING_INSTRUCTIONS)


if __name__ == "__main__":
    cli.run_app(server)
