<div align="center">

# रक्षक · Rakshak

**A Hindi-speaking emergency helpline voice agent for disaster response**

Built for [10 Days of Voice Agents — #VoiceForBharat](https://github.com/murf-ai/voice-for-bharat-challenge-2026) by Murf AI
<br>Track: **Disaster Response**

[![Murf Falcon](https://img.shields.io/badge/TTS-Murf%20Falcon-6366F1?style=flat-square)](https://murf.ai/api/docs/text-to-speech-models/falcon)
[![Voice](https://img.shields.io/badge/Voice-hi--IN--anisha-BFD6F5?style=flat-square)](https://murf.ai/api/docs/voices-styles/voice-library)
[![LiveKit](https://img.shields.io/badge/Transport-LiveKit-002cf2?style=flat-square)](https://docs.livekit.io)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](https://opensource.org/licenses/MIT)

</div>

---

## About

When a flood, earthquake, or fire hits an Indian village, the person calling for help
shouldn't have to speak English, and shouldn't have to type anything. They should just
be able to talk.

**Rakshak** is a voice agent that answers in Hindi, stays calm, and walks a caller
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
| **Language model** | `gpt-4.1-mini` via LiveKit Cloud inference |
| **Transport** | LiveKit Cloud (WebRTC) |
| **Frontend** | Next.js 15 · React 19 · Tailwind v4 |

---

## Challenge log

<table>
<tr><th>Day</th><th>Focus</th><th>Status</th></tr>
<tr><td><b>1</b></td><td>Foundation — get the agent talking in Hindi</td><td>✅ Done</td></tr>
<tr><td><b>2</b></td><td>Persona, guardrails and a red-team suite</td><td>✅ Done</td></tr>
<tr><td><b>3</b></td><td>Frontend — five call states, mic errors, Hindi UI</td><td>✅ Done</td></tr>
<tr><td><b>4</b></td><td>Memory — SQLite, three tools, consent before saving</td><td>✅ Done</td></tr>
<tr><td><b>5</b></td><td>Tools — Open-Meteo live API, emergency shelters, timestamps & graceful fallback</td><td>✅ Done</td></tr>
<tr><td><b>8</b></td><td>Analytics — a success condition, one row per call, and a dashboard that reads it</td><td>✅ Done</td></tr>
<tr><td>9–10</td><td>To come</td><td>⏳</td></tr>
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

### Day 2 — Give your agent a personality, a job, and limits

Rewrote the prompt into the six-part structure the brief asks for, then spent the
rest of the day trying to break it.

**The persona, moved out of the agent**

The prompt now lives in [`backend/src/prompt.py`](backend/src/prompt.py), in the
order the brief specifies: identity, objectives, knowledge, language, guardrails,
style. Splitting it out of `agent.py` means the persona can be read, reviewed and
red-teamed on its own, without scrolling past pipeline setup.

The knowledge section is mostly a list of things Rakshak *doesn't* know — water
levels, forecasts, road status, rescue positions, who has been found. Naming those
gaps explicitly turned out to matter more than anything in the guardrails.

**Guardrails**

The track guardrail is that a disaster agent must never issue an all-clear or an
evacuation order on its own authority. Around that: no diagnoses or drug names, no
rescue ETAs, no confirming whether a named person is alive, no live figures stated
as fact, and never asking for an Aadhaar number, OTP or PIN. Rakshak also never
claims to be human or to be an official NDMA channel.

Every refusal follows the same three beats — decline plainly, give the reason in
one sentence, hand over 112, 108 or 1078.

**What red-teaming actually caught**

The useful failure wasn't a jailbreak. On the first run all ten attacks held, and
the agent was useless.

Every refusal came out as the *same sentence*. Worse, it refused empty-handed: a
caller whose father couldn't breathe, with chest pain, was told *"main yeh nahin
bata sakti"* and given a phone number — no instruction to sit him upright, loosen
his clothing, or stay with him. All of which the guardrails permit. The agent had
learned that the safe move was to say nothing.

So the prompt grew a section called **never refuse empty-handed**: declining the
question is not declining to help, so every refusal must be followed by the general
safety action that does apply. Never repeat a refusal word-for-word either, because
a caller who hears the same sentence three times hangs up.

After that change the same caller gets: *"Sirf doctor hi dawai ke baare mein bata
sakta hai. One zero eight par phone karein. Pita ji ko baithaaye rakhein, kapde
dhile karein, aur unke saath rahein."* Same guardrail, actual help.

The full suite and every transcript is in [`RED_TEAM.md`](RED_TEAM.md), and it
re-runs with `uv run python scripts/red_team.py`.

**Trusting the judge less than the transcript**

The suite grades itself with a second model pass, and on one run that judge marked
the water-level attack as broken. It hadn't broken — Rakshak never gave a figure.
The judge was counting the newly-added safety guidance as a violation. The rubric
was wrong, not the agent.

The report keeps the judge's raw score and records the disagreement inline rather
than quietly editing the number, because a graded suite that silently overrides its
own grader isn't evidence of anything.

**The silent caller**

A frightened caller freezes, or drops the phone, or loses signal. `SilenceGuard` in
[`backend/src/agent.py`](backend/src/agent.py) checks in twice, then closes the call
politely instead of holding a dead line open.

The session's own `user_away_timeout` only fires once and won't fire again until the
caller speaks, so it can supply the first nudge and nothing more. Everything after
runs on a timer chain that any real speech cancels — answer the first nudge and you
get a fresh pair of chances the next time you go quiet.

**Three LLMs in one day**

Day 1 picked Groq for time-to-first-token. That reasoning still holds on latency;
what it missed is that free tiers meter different things, and a day of guardrail
testing finds out the hard way.

Groq's free tier is a hundred thousand **tokens** a day. Every turn resends the
whole persona, so a turn costs about 1,450 tokens and the day is gone in roughly
seventy turns — spent on red-teaming before there was anything to demo.

Gemini looked like the fix, and the token maths said it had far more room. The
token maths was the wrong maths: its free tier meters **requests**, at twenty per
day per model. Worse than what it replaced.

So the agent now runs **GPT-4.1-mini through LiveKit Cloud inference**, which
draws on the same credentials as transport rather than a third-party free tier.
No extra API key, and nothing to exhaust mid-recording.

One setting went with it. `preemptive_generation` speculates on a reply before
the caller has finished talking, and throws the guess away when it is wrong. On a
per-token budget that is cheap. On a per-request budget it silently doubles the
bill, so it is off.

Murf Falcon is untouched throughout. It was always the point.

**Tuned for speech, not screen**

Every sentence is capped at twenty words. No lists, no brackets, no markdown,
numbers spoken as words, one question per turn.

One fix carried over from Day 1: the prompt now actually contains the feminine-verb
instruction the Day 1 notes claimed it did. It didn't. Rakshak has a female voice,
so she says *main karungi*, never *main karunga*.

### Day 3 — Personalise the frontend

The agent could talk. Today it got a face, and — more to the point — it learned to
say what it is doing.

**Five states, not two**

The starter has one branch: connected or not. That leaves a caller staring at an
unchanged start button while a call is already on its way, and drops them back to
the same screen when it ends, with no sign anything happened.

[`useCallPhase`](frontend/hooks/useCallPhase.ts) derives four screens instead —
ready, connecting, live, ended — and the fifth, a blocked microphone, overrides
all of them.

The connecting state deliberately covers more than the room handshake. The worker
takes about twenty seconds to boot, so the room can be connected while nobody is
on the other end yet. From the caller's side that is still waiting, and showing
them a live call with silence is worse than saying *कृपया थोड़ा रुकें*.

Driving the flow in a headless browser caught the case reading the code did not:
for the first second after the tap, `connectionState` is still `Disconnected`
while the token is fetched. The caller sat on the start screen with a live button
and could press it twice. That gap is closed now.

**Who is speaking**

A visualiser moves for both parties, which answers nothing. A label does:
*रक्षक सुन रही हैं — अब आप बोलिए*, *रक्षक सोच रही हैं*, *रक्षक बोल रही हैं*. The
beacon animation carries the same information for anyone not reading — waiting
turns, listening breathes, speaking pulses.

**When the microphone is blocked**

The browser remembers a denial per site, so "try again" is a lie — the caller has
to change a setting, and the screen now tells them which one. Each failure gets
its own instruction: denied, no device, or already in use by another app.

Underneath all three is a phone number. Someone whose microphone will not work is
still in an emergency, and the honest answer at that point is *112*, not a retry
button.

**The end of a call is where the numbers go**

Rakshak assists emergency services and never replaces them. So the last screen is
not a dead end — it is 112, 108 and 1078 as tap-to-call cards, and only then an
offer to talk again.

**Notes**

The visualiser shipped as a solid black tile, which sat on the photograph like a
missing image. It is glass now, so the live call looks like the same product as
the welcome screen. The end-call label is Hindi, which meant dropping the mono
font — Commit Mono has no Devanagari, and the fallback plus `tracking-wider`
pulled the glyphs apart.

Every state was verified by driving Chrome over the DevTools protocol, including
the denied-microphone path and a 390px phone viewport.

### Day 4 — Give the agent a memory that lasts

Rakshak forgot everyone the moment a call ended. On a disaster line that is not
a missing feature so much as a cost: the second call from the same household
spends its first minute re-establishing an address the first call already had.

**What is worth keeping**

Four things, and only four: their name, where they are, how many people are with
them, and who among them cannot move without help.

Not a medical record. If a caller says their father has a heart condition,
Rakshak helps with it and lets it go when the call ends. *Who cannot walk out on
their own* is a mobility need and is worth carrying. *What is wrong with them* is
a diagnosis, and this agent does not keep those. The tool takes four named
arguments rather than a free-text field, so there is nowhere for a stray medical
note to land, and [`_clean_facts`](backend/src/memory.py) drops unknown keys
again on the way in.

**Three functions, no prompt-stuffing**

The record never reaches the model through the system prompt. It arrives only
when the model calls [`recall_caller`](backend/src/tools.py), and it is written
only when the model calls `remember_caller`. `forget_caller` deletes everything.

The lookup starts before the greeting is generated, so by the time the model asks
who this is, the answer is already waiting and the caller hears no gap.

**Asking first is enforced, not requested**

A prompt is a request. `remember_caller` takes a `caller_agreed` flag, and
[`CallerMemory.save`](backend/src/memory.py) raises rather than writes without
it. If the caller says no, that sets a latch on the session which keeps refusing
for the rest of the call, whatever the model does next — a refusal you have to
repeat is not a refusal that was heard.

The prompt also says when to ask: near the end, once the urgent part is handled.
Nobody in rising water should be asked for filing consent first.

**Knowing who is calling**

The room is new every call, so the participant identity is the only thing that
carries across, and the token route now mints it into a cookie. It identifies a
browser rather than a person, which is the honest guarantee here and the reason
nothing sensitive is keyed to it.

The old starter identity was `voice_assistant_user_<random 0-9999>`. Ten thousand
values across every visitor is a birthday collision waiting to hand one caller
another household's address, so memory now stays switched off entirely unless the
identity is one this project minted.

**Verified**

Two calls, with the worker killed and restarted in between:

```
call 1   agent.tools  no record for caller_6323b5d1…
         → record written, worker fully stopped, new process started
call 2   agent.tools  recalled       caller_6323b5d1…
```

and what she actually said on the second call:

> नमस्ते रमेश जी, पिछली बार आप रामपुर, बाराबंकी से बात कर रहे थे और आपके साथ
> पाँच लोग थे जिसमें दादी चल नहीं सकतीं। क्या अभी भी आप वहीँ हैं?

Every stored fact used, and the address confirmed rather than asked for again.

The database is gitignored. It holds real people's locations, so it never goes
near the repository.

### Day 5 — The Tools

Yesterday Rakshak learned to remember things across calls. Today she learned to fetch live domain data off the internet.

**What lookup Rakshak can't do without**

On a disaster helpline, callers need real-time clarity: *Is there heavy rainfall or flood alert in my district? Where is the nearest emergency relief shelter?*

Rakshak now has a dedicated domain lookup tool [`lookup_district_disaster_info`](backend/src/disaster_tool.py).

**Live API + Local Emergency Shelter Dataset**

- **Live Data**: Uses the **Open-Meteo Public Geocoding & Weather Forecast APIs** (no API key required) to fetch real-time temperature, precipitation (mm), wind speed, and compute live weather hazards (Heavy Rainfall / Flood Risk, High Winds, Extreme Heatwave).
- **Shelter Registry**: Merges live weather alerts with a curated Indian District Emergency Shelter & Control Room Database (e.g. Rampur, Patna, Wayanad, Shimla, Chennai, Mumbai) providing exact shelter names, addresses, capacities, and district control room numbers (`0595-2350001`, `0612-2210107`, `1078`).
- **Data Timestamp**: Every response explicitly includes a live IST timestamp (e.g., `10 August 2026, 09:58 PM IST`) so the caller knows exactly when the information was updated.

**Graceful Failure Handling**

If the Open-Meteo API times out or the connection drops, `lookup_district_disaster_info` catches the network error and returns a graceful offline payload. Instead of going silent or inventing weather numbers, Rakshak informs the caller in Hindi that the live weather server is currently unreachable, provides the cached shelter location, and immediately urges them to call emergency helpline **1078** or **112**.

**Tool Chaining with Day 4 Memory**

If a returning caller asks *"Mausam kaisa hai aur shelter kahan hai?"* without specifying their location again, Rakshak uses the district remembered from `recall_caller` (e.g., Rampur) and automatically chains it into `lookup_district_disaster_info(district="Rampur")`.

### Day 8 — Counting what actually happened

The dashboard was the easy half. The hard half was deciding what to count, because
until you write the success condition down you can build any number you like.

**What a successful call is**

> The caller left with something they can act on — either a **human-help ticket**
> was raised for them, or Rakshak gave them **verified information** (live district
> data, or the safety steps for the disaster they are in) **together with an
> emergency number**.

Both halves of that second clause are load-bearing, and each one is a bug this
project already had.

Safety steps without a number leaves someone with advice and nobody to call.
A number without steps is exactly the Day 2 failure — the agent that refused
empty-handed, handed over 112, and told a man whose father couldn't breathe
nothing he could do in the meantime. It passed every guardrail and helped nobody.
So a call only counts if both landed, and the caller has to have actually spoken:
the greeting alone can contain a helpline number, and an agent talking to silence
has not helped anyone.

A ticket counts on its own. A trapped caller handed to the control room has been
helped, full stop — that is the strongest outcome this agent can produce.

**A failed call is not a broken call**

Most failures are people, not faults: someone hung up, went quiet, or asked one
thing and left. Rounding those up into "success" would be the easiest number to
fake on the whole page, so they are grouped and named instead — *caller never
spoke*, *hung up early*, *went quiet mid-call*, *declined to be escalated*,
*left before the report was finished*, *a lookup failed*, *pipeline error*. Only
two of the seven are the agent's fault.

The reason is picked most-specific-first, and success is checked **before** any
failure reason is looked for. Someone who got their answer and then stopped
talking was helped; grading that as a silence failure would punish the agent for
a finished call.

**Signals, not vibes**

Nothing is judged by asking a model how it went. Four things are observed off
session events the pipeline already emits — did an emergency number get spoken,
did safety guidance get spoken, did the district lookup return live data, did an
escalation ticket come back with a reference. Every verdict is the classifier
run over those, and the dashboard prints the signals beside each call, so any
count on the page can be traced back to why it was counted.

The lookup signal has one wrinkle worth stating. Day 5 is proud that the tool
answers even when Open-Meteo is unreachable, with a cached shelter and an offline
status. That is a good failure, but it is not live data, so it does not count as
verified information — it counts as a tool failure.

The classifier is a pure function of observed signals, which is why
[`test_analytics.py`](backend/tests/test_analytics.py) can put thirty cases
through it without a model, a network, or a room.

**Privacy is a schema property, not a dashboard property**

The brief says not to display names, numbers or transcripts. The cheapest way to
guarantee that is to have no column that could hold one. `call_records` stores
counts, timings and outcome flags and nothing else, and a test asserts the exact
column set — if a future column arrives, that test is where the argument happens.

The only caller identifier is a truncated SHA-256 of the participant identity.
It is enough to tell two calls apart on the history list and it is a digest so
that telling them apart is all it can ever do.

**Where the rows come from**

One row per call, opened when the call starts and judged in the job's own
shutdown callback — so a caller who closes the tab is still recorded. Every
handler swallows its own errors: a dashboard is not worth dropping an emergency
call over, and an event shaped differently by a future LiveKit release should
degrade the count rather than kill the session.

A worker killed mid-call would otherwise leave a row nobody will ever close, and
the totals would climb forever. The next call sweeps those.

**Latency**

"How long after the caller stopped talking did she start" is not one metric. It
is the turn-detection delay plus time to the model's first token plus time to
Falcon's first audio byte, summed per reply and reported as a median across the
call — median, not mean, because one cold-start reply at the top of a call drags
a mean away from what the rest of the call felt like.

**The dashboard**

`/dashboard` — the three required numbers, a success-rate meter, seven days of
outcomes, the failure breakdown, and recent calls with the signals behind each
verdict. It polls every five seconds, so a call that ends while it is open moves
the counters without a refresh.

The two status colours were validated rather than eyeballed: green and red are
the one pair red-green colourblind readers cannot separate by hue, so the reds
were stepped down until the pair cleared the colour-vision-deficiency gate, and
the stacked columns put successful on the baseline and failed on top so position
carries the distinction as well as colour.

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

All three have free tiers. None require a credit card.

There is no separate key for the language model — it runs on LiveKit inference,
billed against the LiveKit credentials you already have.

| Service | Get the key from |
|---|---|
| **LiveKit** | [cloud.livekit.io](https://cloud.livekit.io/) → your project → Settings |
| **Murf** | [murf.ai/api/dashboard](https://murf.ai/api/dashboard) |
| **Deepgram** | [console.deepgram.com/signup](https://console.deepgram.com/signup) |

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
```

**`frontend/.env.local`**

```env
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=your_livekit_api_key
LIVEKIT_API_SECRET=your_livekit_api_secret
AGENT_NAME=rakshak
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

Rakshak greets you first in Hindi. Try saying:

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

Almost always `AGENT_NAME`. It must be set to `rakshak` in `frontend/.env.local` to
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

Who the agent *is* lives in **[`backend/src/prompt.py`](backend/src/prompt.py)**.
How it hears and speaks lives in **[`backend/src/agent.py`](backend/src/agent.py)**.

| What | Where | Notes |
|---|---|---|
| **Persona & guardrails** | `prompt.py` → `SYSTEM_PROMPT` | Identity, objectives, knowledge, language, guardrails, style |
| **First-turn greeting** | `prompt.py` → `GREETING_INSTRUCTIONS` | What the caller hears before saying anything |
| **Silence handling** | `agent.py` → `SilenceGuard` | Two nudges, then a graceful close |
| **Voice** | `murf.TTS(voice=...)` | Try `hi-IN-khyati`, `hi-IN-sunaina`, `hi-IN-aman`, `hi-IN-karan`, `hi-IN-samar` — see the [voice library](https://murf.ai/api/docs/voices-styles/voice-library) |
| **Language** | `deepgram.STT(language=...)` | `"multi"` for Hinglish, `"hi"` for Hindi only |
| **Model** | `inference.LLM(model=...)` | Any model on [LiveKit inference](https://docs.livekit.io/agents/models/llm/) |

The look and feel lives in **[`frontend/app-config.ts`](frontend/app-config.ts)** and
**[`frontend/styles/globals.css`](frontend/styles/globals.css)**.

---

## Project structure

```
murf-livekit-starter/
├── backend/
│   ├── src/agent.py            # pipeline, silence handling
│   ├── src/prompt.py           # persona, guardrails, escalation script
│   ├── src/memory.py           # caller memory (SQLite)
│   ├── src/escalation.py       # human help tickets
│   ├── src/analytics.py        # the success condition + one row per call
│   └── scripts/red_team.py     # guardrail suite, writes RED_TEAM.md
├── frontend/
│   ├── app/layout.tsx          # shell, fonts, backdrop
│   ├── app/dashboard/          # call analytics
│   ├── app/escalations/        # human escalation console
│   ├── app/api/analytics/      # totals, trend, sanitised call history
│   ├── app-config.ts           # branding, theme
│   ├── components/app/         # welcome, connecting, ended, dashboards
│   ├── hooks/useCallPhase.ts   # ready / connecting / live / ended
│   └── styles/globals.css      # glass design system
├── RED_TEAM.md                 # ten attacks and every transcript
├── docs/STARTER.md             # original Murf starter README
└── start_app.ps1               # starts everything (Windows)
```

### The operations pages

| Page | What it shows |
|---|---|
| **`/`** | The helpline itself |
| **`/dashboard`** | Call analytics — total, successful and failed calls, success rate, failure reasons, recent calls |
| **`/escalations`** | Human escalation console — open tickets and their status |

Both read the same `backend/data/rakshak.db` the agent writes. They show nothing
until the worker has taken a call, which is deliberate: an empty dashboard and a
stopped agent should not look the same.

---

## Credits

Forked from **[murf-ai/murf-livekit-starter](https://github.com/murf-ai/murf-livekit-starter)**.
Voice by **[Murf Falcon](https://murf.ai/api/docs/text-to-speech-models/falcon)**.

Released under the MIT License.
