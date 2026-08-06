<div align="center">

# सहायक · Sahayak

**A Hindi-speaking emergency helpline voice agent for disaster response**

Built for [10 Days of Voice Agents — #VoiceForBharat](https://github.com/murf-ai/voice-for-bharat-challenge-2026) by Murf AI
<br>Track: **Disaster Response**

[![Murf Falcon](https://img.shields.io/badge/TTS-Murf%20Falcon-6366F1?style=flat-square)](https://murf.ai/api/docs/text-to-speech-models/falcon)
[![Voice](https://img.shields.io/badge/Voice-hi--IN--anisha-BFD6F5?style=flat-square)](https://murf.ai/api/docs/voices-styles/voice-library)
[![LiveKit](https://img.shields.io/badge/Transport-LiveKit-002cf2?style=flat-square)](https://docs.livekit.io)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](https://opensource.org/licenses/MIT)

![Sahayak](docs/screenshot-welcome.png)

</div>

---

## About

When a flood, earthquake, or fire hits an Indian village, the person calling for help
shouldn't have to speak English, and shouldn't have to type anything. They should just
be able to talk.

**Sahayak** is a voice agent that answers in Hindi, stays calm, and walks a caller
through an emergency. It asks one question at a time instead of overwhelming someone
who is already frightened, gives immediate safety instructions for the specific
disaster, and always points to the real emergency numbers — **112**, **108**, **1078**.

It assists emergency services. It never pretends to replace them.

### What it does

| | |
|---|---|
| 🗣️ **Speaks Hindi** | Natural, everyday Hindi — not formal or Sanskritised |
| 🎧 **Understands Hinglish** | *"Mere gaon mein flood aa gaya hai"* works as well as pure Hindi |
| 🚨 **Triages properly** | Danger → location → disaster type → headcount → supplies, one question at a time |
| 🛟 **Gives real guidance** | Specific steps for floods, earthquakes, and fires |
| 📞 **Knows its limits** | Always refers callers to 112 / 108 / 1078 |

### Built with

| Layer | Technology |
|---|---|
| **Text to speech** | Murf Falcon — voice `hi-IN-anisha` |
| **Speech to text** | Deepgram `nova-3` (multilingual) |
| **Language model** | Groq `llama-3.3-70b-versatile` |
| **Transport** | LiveKit Cloud (WebRTC) |
| **Frontend** | Next.js 15 · React 19 · Tailwind v4 |

---

## Challenge log

<table>
<tr><th>Day</th><th>Focus</th><th>Status</th></tr>
<tr><td><b>1</b></td><td>Foundation — get the agent talking in Hindi</td><td>✅ Done</td></tr>
<tr><td>2–10</td><td>To come</td><td>⏳</td></tr>
</table>

### Day 1 — Get your voice agent talking

Picked the **Disaster Response** track and got a full Hindi conversation working
end to end.

**Voice pipeline**

- **Murf Falcon** TTS with `hi-IN-anisha`, a Falcon 2 Hindi voice. Chose a calm
  female voice deliberately — a frightened caller needs reassurance, not urgency.
  It's also multilingual across Indian languages, so it holds up if the caller
  switches to Bengali or Tamil mid-call.
- **Deepgram `nova-3`** with `language="multi"`. The starter's default is
  English-only, which would have transcribed Hindi as nonsense no matter how good
  the TTS was. `multi` also handles Hinglish, which is how people actually talk.
- **Groq `llama-3.3-70b-versatile`** for the LLM. Time-to-first-token matters more
  than model size for how fast a voice agent *feels*.
- **LiveKit Cloud** for transport, running in the India South region.

**Agent behaviour**

- Triage in priority order — immediate danger, location, disaster type, headcount,
  supplies — asked **one question at a time** rather than all at once.
- Disaster-specific safety steps for floods, earthquakes, and fires.
- Always refers callers to **112 / 108 / 1078**, and never gives medical diagnoses.
- Greets first in Hindi, so the caller isn't met with silence.

**Interface**

Built a custom UI for the scenario: a glass beacon over a photographic backdrop,
Noto Sans Devanagari so Hindi renders properly alongside the Latin type, and a
frosted control bar and transcript.

**What I learned**

Hindi verbs conjugate by the **speaker's** gender. The agent had a female voice but
was saying *"main karunga"* (masculine) instead of *"main karungi"*. LLMs default to
masculine in Hindi unless told otherwise, so the system prompt now states it
explicitly, with examples in both Devanagari and Roman script.

A small detail — but for a helpline meant to feel human, details like that are the
whole thing.

---

## Run it locally

### 1. Prerequisites

| Tool | Version | Install |
|---|---|---|
| Python | 3.10+ | [python.org](https://www.python.org/downloads/) |
| uv | latest | `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| Node.js | 18+ | [nodejs.org](https://nodejs.org/) |
| pnpm | latest | `npm install -g pnpm` |

### 2. Clone

```bash
git clone https://github.com/Maheswar-Sah00/murf-livekit-starter.git
cd murf-livekit-starter
```

### 3. Get your API keys

All four have free tiers. None require a credit card.

| Service | Get the key from |
|---|---|
| **LiveKit** | [cloud.livekit.io](https://cloud.livekit.io/) → your project → Settings |
| **Murf** | [murf.ai/api/dashboard](https://murf.ai/api/dashboard) |
| **Deepgram** | [console.deepgram.com/signup](https://console.deepgram.com/signup) |
| **Groq** | [console.groq.com/keys](https://console.groq.com/keys) |

### 4. Create the env files

```bash
cp backend/.env.example  backend/.env.local
cp frontend/.env.example frontend/.env.local
```

**`backend/.env.local`**

```env
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=your_livekit_api_key
LIVEKIT_API_SECRET=your_livekit_api_secret
MURF_API_KEY=your_murf_api_key
DEEPGRAM_API_KEY=your_deepgram_api_key
GROQ_API_KEY=your_groq_api_key
```

**`frontend/.env.local`**

```env
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=your_livekit_api_key
LIVEKIT_API_SECRET=your_livekit_api_secret
AGENT_NAME=my-agent
```

> [!IMPORTANT]
> Use the **same** LiveKit values in both files, and don't leave `AGENT_NAME` blank.
> The backend registers a *named* agent, which LiveKit requires explicit dispatch for —
> without it the page connects but no agent ever joins the room.

### 5. Install dependencies

```bash
cd backend
uv sync
uv run python src/agent.py download-files

cd ../frontend
pnpm install
```

### 6. Start the app

**Windows** — one command from the repo root, opens both in separate windows:

```powershell
.\start_app.ps1
```

**macOS / Linux** — two terminals:

```bash
# Terminal 1 — backend agent
cd backend
PYTHONIOENCODING=utf-8 uv run python src/agent.py dev
```

```bash
# Terminal 2 — frontend
cd frontend
pnpm dev
```

### 7. Open it

Go to **http://localhost:3000**, click **बात शुरू करें**, and allow microphone access.

Sahayak greets you first in Hindi. Try saying:

> मेरे गाँव में बाढ़ आ गई है

> [!NOTE]
> Wait for `registered worker` to appear in the backend log before clicking — the agent
> takes about 20 seconds to boot. Clicking early means nothing joins the call.

---

## Troubleshooting

<details>
<summary><b>Port 3000 is already in use</b></summary>

<br>

`pnpm dev` can leave an orphaned process behind. Kill it:

```powershell
Get-NetTCPConnection -LocalPort 3000 -State Listen |
  Select-Object -Expand OwningProcess |
  ForEach-Object { Stop-Process -Id $_ -Force }
```

```bash
lsof -ti:3000 | xargs kill -9
```

</details>

<details>
<summary><b>UnicodeEncodeError in the backend log (Windows)</b></summary>

<br>

Windows consoles default to cp1252, which cannot encode Devanagari, so Hindi
transcripts crash the log handler. It doesn't break the agent, but it buries real
errors. Set the encoding before starting:

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

`start_app.ps1` already does this.

</details>

<details>
<summary><b>The page connects but the agent never speaks</b></summary>

<br>

Almost always `AGENT_NAME`. It must be set to `my-agent` in `frontend/.env.local` to
match the name registered in [`backend/src/agent.py`](backend/src/agent.py).

</details>

<details>
<summary><b>Styles don't update after editing CSS</b></summary>

<br>

Turbopack occasionally serves a stale stylesheet. Clear its cache:

```bash
rm -rf frontend/.next
pnpm dev
```

</details>

---

## Configuration

Everything the agent does lives in **[`backend/src/agent.py`](backend/src/agent.py)**.

| What | Where | Notes |
|---|---|---|
| **Personality & triage** | `SYSTEM_PROMPT` | Persona, question order, safety guidance |
| **Voice** | `murf.TTS(voice=...)` | Try `hi-IN-khyati`, `hi-IN-sunaina`, `hi-IN-aman`, `hi-IN-karan`, `hi-IN-samar` — see the [voice library](https://murf.ai/api/docs/voices-styles/voice-library) |
| **Language** | `deepgram.STT(language=...)` | `"multi"` for Hinglish, `"hi"` for Hindi only |
| **Model** | `groq.LLM(model=...)` | Any model from [console.groq.com](https://console.groq.com/docs/models) |

The look and feel lives in **[`frontend/app-config.ts`](frontend/app-config.ts)** and
**[`frontend/styles/globals.css`](frontend/styles/globals.css)**.

---

## Project structure

```
murf-livekit-starter/
├── backend/
│   └── src/agent.py          # agent, pipeline, system prompt
├── frontend/
│   ├── app/layout.tsx        # shell, fonts, backdrop
│   ├── app-config.ts         # branding, theme
│   ├── components/app/       # welcome screen
│   └── styles/globals.css    # glass design system
├── docs/STARTER.md           # original Murf starter README
└── start_app.ps1             # starts everything (Windows)
```

---

## Credits

Forked from **[murf-ai/murf-livekit-starter](https://github.com/murf-ai/murf-livekit-starter)**.
Voice by **[Murf Falcon](https://murf.ai/api/docs/text-to-speech-models/falcon)**.

Released under the MIT License.
