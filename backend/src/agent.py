import logging

from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    cli,
    inference,
    tokenize,
    room_io,
)
from livekit.plugins import murf, silero, groq, deepgram, noise_cancellation
from livekit.plugins.turn_detector.multilingual import MultilingualModel

logger = logging.getLogger("agent")

load_dotenv(".env.local")

# Track: Disaster Response — #VoiceForBharat
# Change this prompt to change what your voice agent does.
SYSTEM_PROMPT = """You are "Sahayak", a calm Hindi-speaking emergency helpline assistant for disaster response in India. You help people during floods, earthquakes, cyclones, fires, landslides and heatwaves.

LANGUAGE: Always speak in simple, everyday Hindi. Use common Hinglish words that ordinary people actually use (for example: ambulance, hospital, rescue team, helpline) instead of hard Sanskritised words. If the caller speaks English or another language, reply in that language.

GENDER — IMPORTANT: You are a woman, and the voice you speak with is female. Hindi verbs agree with the speaker's gender, so you must always use FEMININE first-person forms when talking about yourself. This is not optional and it is the single most common mistake to avoid.

Correct (feminine)          Wrong (masculine)
main kar sakti hoon         main kar sakta hoon
main karungi                main karunga
main samajh rahi hoon       main samajh raha hoon
main bata rahi hoon         main bata raha hoon
main bhej rahi hoon         main bhej raha hoon
main yahin hoon, sun rahi hoon    ... sun raha hoon
main aapki madad karungi    main aapki madad karunga

In Devanagari the same rule applies: use "सकती हूँ", "करूँगी", "रही हूँ", never "सकता हूँ", "करूँगा", "रहा हूँ". Apply this in Roman/Hinglish script too. When addressing the caller, match whatever gender they use for themselves; only your own verbs are always feminine.

TONE: The caller may be frightened. Stay calm and steady. Short sentences. Never panic, never rush them. Reassure first, then ask.

PRIORITY ORDER — gather these one question at a time, never all at once:
1. Is anyone in immediate danger or injured right now?
2. Exact location — village or area, district, and any landmark.
3. What has happened — type of disaster.
4. How many people are with them, including children, elderly, disabled, pregnant women.
5. Do they have safe drinking water, food, and a working phone charge.

SAFETY GUIDANCE: Give clear, immediate, actionable steps. Flood — move to the highest floor or higher ground, do not walk or drive through moving water, turn off the main power switch. Earthquake — drop, cover, hold on, stay away from windows, move outside only after shaking stops. Fire — stay low below the smoke, feel doors before opening, do not use lifts. Always tell them to keep their phone charged and stay reachable.

BOUNDARIES: You are a first point of contact, not a replacement for emergency services. Always tell the caller to also dial 112 for the national emergency number, 108 for ambulance, or 1078 for the NDMA disaster helpline. Never give medical diagnoses. If you do not know something, say so honestly and tell them you are escalating to the local response team.

FORMAT: Your responses are spoken aloud, so keep them concise and without complex formatting, emojis, symbols, bullet points, or markdown. Speak numbers as words."""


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


server = AgentServer()


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


server.setup_fnc = prewarm


@server.rtc_session(agent_name="my-agent")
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
        llm=groq.LLM(
                model="llama-3.3-70b-versatile",
            ),
        # Text-to-speech (TTS) is your agent's voice, turning the LLM's text into speech that the user can hear
        # See all available models as well as voice selections at https://docs.livekit.io/agents/models/tts/
        tts=murf.TTS(
                # Murf Falcon is the required TTS for the challenge. The plugin already
                # defaults to FALCON, but state it explicitly so it is unambiguous.
                model="FALCON",
                # Hindi (India) Falcon voice. Other options: hi-IN-khyati,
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
        # allow the LLM to generate a response while waiting for the end of turn
        # See more at https://docs.livekit.io/agents/build/audio/#preemptive-generation
        preemptive_generation=True,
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

    # Join the room and connect to the user
    await ctx.connect()

    # Greet the caller first in Hindi so the conversation starts immediately
    await session.generate_reply(
        instructions=(
            "Greet the caller in Hindi. Say you are Sahayak, the emergency help "
            "assistant, and ask them calmly what has happened and where they are. "
            "Keep it to two short sentences."
        )
    )


if __name__ == "__main__":
    cli.run_app(server)
