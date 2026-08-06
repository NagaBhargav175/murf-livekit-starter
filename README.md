# सहायक · Sahayak

**A Hindi-speaking emergency helpline voice agent for disaster response.**

Built for **[10 Days of Voice Agents — #VoiceForBharat](https://github.com/murf-ai/voice-for-bharat-challenge-2026)** by Murf AI.
Track: **Disaster Response** · Day 1 of 10

[![Murf Falcon](https://img.shields.io/badge/TTS-Murf%20Falcon-6366F1)](https://murf.ai/api/docs/text-to-speech-models/falcon)
[![Voice](https://img.shields.io/badge/Voice-hi--IN--anisha-BFD6F5)](https://murf.ai/api/docs/voices-styles/voice-library)
[![LiveKit](https://img.shields.io/badge/Transport-LiveKit-002cf2)](https://docs.livekit.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

![Sahayak welcome screen](docs/screenshot-welcome.png)

---

## The idea

When a flood, earthquake, or fire hits an Indian village, the person calling for help
shouldn't have to speak English, and shouldn't have to type anything. They should just
be able to talk.

Sahayak answers in Hindi, stays calm, asks one question at a time, and gives immediate
safety instructions — then hands off to real emergency services. It **assists** 112 /
108 / 1078. It never pretends to replace them.

---

## Pipeline

```mermaid
flowchart LR
    A[🎙️ Caller speaks Hindi] -->|audio| B[Deepgram nova-3<br/>language: multi]
    B -->|text| C[Groq<br/>llama-3.3-70b]
    C -->|Hindi text| D[Murf Falcon<br/>hi-IN-anisha]
    D -->|audio| E[LiveKit]
    E -->|stream| F[🔊 Caller hears]

    style A fill:#1b2740,stroke:#8fa6c4,color:#fff
    style B fill:#185FA5,stroke:#85B7EB,color:#fff
    style C fill:#534AB7,stroke:#AFA9EC,color:#fff
    style D fill:#0F6E56,stroke:#5DCAA5,color:#fff
    style E fill:#D85A30,stroke:#F0997B,color:#fff
    style F fill:#1b2740,stroke:#8fa6c4,color:#fff
```

| Layer | Choice | Why |
|---|---|---|
| **TTS** | **Murf Falcon**, `hi-IN-anisha` | Calm female Indian voice — a frightened caller needs reassurance, not urgency. Falcon 2 voice, multilingual across Indian languages, so it holds up if the caller switches to Bengali or Tamil. |
| **STT** | Deepgram `nova-3`, `language="multi"` | Nobody in India speaks one language at a time. `multi` handles Hinglish — *"mere gaon mein flood aa gaya hai"* transcribes as well as pure Hindi. The default English-only config does not. |
| **LLM** | Groq `llama-3.3-70b-versatile` | Fast time-to-first-token, which matters more than model size for perceived voice latency. |
| **Transport** | LiveKit Cloud | WebRTC, low latency, India South region. |

---

## Day 1 — what works

- [x] Two-way Hindi conversation, end to end
- [x] Agent greets first in Hindi so the caller isn't met with silence
- [x] Emergency triage — danger → location → disaster type → headcount → supplies, **one question at a time**
- [x] Per-disaster safety guidance (flood / earthquake / fire)
- [x] Always refers callers to 112, 108, 1078
- [x] Handles Hindi, Hinglish, and English input
- [x] Custom UI built for the scenario

### One detail worth calling out

Hindi verbs conjugate by the **speaker's** gender. The agent has a female voice but was
saying *"main karunga"* (masculine) instead of *"main karungi"*. LLMs default to
masculine in Hindi unless told otherwise — so the system prompt now states it
explicitly, with examples in both Devanagari and Roman script.

---

## Quickstart

**Prerequisites:** Python 3.10+, [uv](https://docs.astral.sh/uv/), Node 18+, pnpm

```bash
git clone https://github.com/Maheswar-Sah00/murf-livekit-starter.git
cd murf-livekit-starter
```

**1. Keys** — copy `.env.example` → `.env.local` in both `backend/` and `frontend/`:

| Variable | Where | Free tier |
|---|---|---|
| `LIVEKIT_URL` / `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` | [cloud.livekit.io](https://cloud.livekit.io/) | yes |
| `MURF_API_KEY` | [murf.ai/api/dashboard](https://murf.ai/api/dashboard) | yes |
| `DEEPGRAM_API_KEY` | [console.deepgram.com](https://console.deepgram.com/signup) | $200 credit, no card |
| `GROQ_API_KEY` | [console.groq.com/keys](https://console.groq.com/keys) | yes, no card |

Use the **same** LiveKit values in both files. Set `AGENT_NAME=my-agent` in
`frontend/.env.local` — the backend registers a named agent, which requires explicit
dispatch; leaving it blank means the frontend connects but no agent ever joins.

**2. Install**

```bash
cd backend  && uv sync && uv run python src/agent.py download-files
cd ../frontend && pnpm install
```

**3. Run**

```powershell
# Windows
.\start_app.ps1
```

```bash
# macOS / Linux — two terminals
cd backend && PYTHONIOENCODING=utf-8 uv run python src/agent.py dev
cd frontend && pnpm dev
```

Open **http://localhost:3000**, click **बात शुरू करें**, allow the microphone.

Wait for `registered worker` in the backend log before connecting — it takes ~20s.

> On Windows, `PYTHONIOENCODING=utf-8` matters: consoles default to cp1252, which can't
> encode Devanagari, so every Hindi transcript throws `UnicodeEncodeError` in the log.
> `start_app.ps1` sets it for you.

---

## Configuration

Everything lives in [`backend/src/agent.py`](backend/src/agent.py):

- **`SYSTEM_PROMPT`** — persona, triage order, safety guidance, gender agreement
- **`murf.TTS(...)`** — voice. Alternatives: `hi-IN-khyati`, `hi-IN-sunaina`, `hi-IN-aman`, `hi-IN-karan`, `hi-IN-samar`. Browse the [voice library](https://murf.ai/api/docs/voices-styles/voice-library).
- **`deepgram.STT(...)`** — set `language="hi"` for Hindi only, `"multi"` for code-switching
- **`groq.LLM(...)`** — swap the model here

UI theming is in [`frontend/app-config.ts`](frontend/app-config.ts) and
[`frontend/styles/globals.css`](frontend/styles/globals.css).

---

## Credits

Forked from **[murf-ai/murf-livekit-starter](https://github.com/murf-ai/murf-livekit-starter)** —
the original starter README is preserved at [`docs/STARTER.md`](docs/STARTER.md).

Voice by [Murf Falcon](https://murf.ai/api/docs/text-to-speech-models/falcon) ·
Built for [#VoiceForBharat](https://github.com/murf-ai/voice-for-bharat-challenge-2026)

MIT
