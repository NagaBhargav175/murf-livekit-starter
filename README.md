<div align="center">

# रक्षक · Rakshak

**A Hindi-speaking emergency helpline voice agent for disaster response**

Built for [10 Days of Voice Agents — #VoiceForBharat](https://github.com/murf-ai/voice-for-bharat-challenge-2026) by Murf AI
<br>Track: **Disaster Response**

[![Murf Falcon](https://img.shields.io/badge/TTS-Murf%20Falcon-6366F1?style=flat-square)](https://murf.ai/api/docs/text-to-speech-models/falcon)
[![Voice](https://img.shields.io/badge/Voice-hi--IN--anisha-BFD6F5?style=flat-square)](https://murf.ai/api/docs/voices-styles/voice-library)
[![LiveKit](https://img.shields.io/badge/Transport-LiveKit-002cf2?style=flat-square)](https://docs.livekit.io)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](https://opensource.org/licenses/MIT)

![Rakshak](docs/screenshot-welcome.png)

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
| **Language model** | Groq `llama-3.3-70b-versatile` |
| **Transport** | LiveKit Cloud (WebRTC) |
| **Frontend** | Next.js 15 · React 19 · Tailwind v4 |

---

## Challenge log

<table>
<tr><th>Day</th><th>Focus</th><th>Status</th></tr>
<tr><td><b>1</b></td><td>Foundation — get the agent talking in Hindi</td><td>✅ Done</td></tr>
<tr><td><b>6</b></td><td>Outbound — the agent places the call</td><td>✅ Done</td></tr>
<tr><td>7–10</td><td>To come</td><td>⏳</td></tr>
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

### Day 6 — Make outbound calls

Until today Rakshak only ever answered. The person in trouble had to find the
number, dial it, and already know help existed. That is the wrong way round for
a flood: by the time someone calls, the water is already in the house.

So Day 6 inverts it. **The district issues a warning and Rakshak rings the
households on the register before the water arrives** — and follows up
afterwards with a welfare check on the homes flagged as vulnerable.

**The hard part isn't dialling, it's the first ten seconds**

An outbound call is a stranger's voice on your phone that you did not ask for.
In India that shape is overwhelmingly a scam, so the opening has to earn the
call before it asks for anything. Rakshak's opening is **spoken verbatim, not
generated** — an LLM improvising the compliance-critical sentences will drift,
and drift here is the difference between a warning and a fraud call:

> नमस्ते सुनीता देवी जी। मैं रक्षक बोल रही हूँ, आपदा चेतावनी सेवा की ओर से, और मैं आपको इसलिए फ़ोन कर रही हूँ क्योंकि **दरभंगा ज़िले में अगले छह घंटों में बाढ़ का पानी आने की चेतावनी** जारी हुई है, और आपका गाँव उस इलाके में है। यह सिर्फ़ एक चेतावनी कॉल है, **इसमें आपसे कोई पैसा या बैंक की जानकारी नहीं माँगी जाएगी**, और अगर आप आगे ऐसी कॉल नहीं चाहते तो बस कहिए **मुझे कॉल मत कीजिए**, मैं आपका नंबर सूची से हटा दूँगी। सबसे ज़रूरी बात, अभी अपने घर की सबसे ऊपरी मंज़िल पर या किसी ऊँची जगह पर चले जाइए।

Who is calling, why this household, and how to make it stop — all inside the
first two sentences. The life-saving instruction lands immediately after, before
any question is asked, because in a critical alert that is the only sentence that
actually matters.

Say *"मुझे कॉल मत कीजिए"* at any point and the agent stops mid-flow, writes the
number to a do-not-call register, confirms it, and hangs up. It never argues and
never tries once more — including on a critical alert.

**Telephony**

Twilio Elastic SIP Trunk → LiveKit outbound trunk → SIP participant dialled into
the agent's room. The agent places the call itself from inside the job, so a
failure to connect is something it can read and classify rather than a crash.
`scripts/setup_outbound_trunk.py` registers the trunk for either Twilio or
Linphone, so the free-tier escape hatch is a one-word env change.

**Outcome handling**

Inbound has one failure mode — nobody calls. Outbound has five, and each one
means something different:

| Outcome | How it's detected | Retry rule (critical / other) |
|---|---|---|
| **Completed** | agent called `end_call` | never |
| **Opted out** | they asked to be removed | **never**, at any severity |
| **Busy** | SIP 486 / 600 | 5 tries, 2 min apart / 3 tries, 5 min |
| **No answer** | SIP 408 / 480 / 487 | 5 tries, 5 min apart / 3 tries, 15 min |
| **Declined** | SIP 603 — a human pressed reject | 1 extra try / none |
| **Voicemail** | no speech at all through the opening | 3 tries / 2 tries |
| **Hung up immediately** | SIP participant disconnects before the alert lands | 3 tries / 2 tries |
| **Trunk error** | SIP 5xx, 401, 407 | 5 tries, 30s apart — our fault, not theirs |

Critical alerts push harder and come back sooner. A decline gets exactly one
more ring on an evacuation order and then stops, because a rejection is not
consent to keep dialling.

Voicemail is the interesting one, because SIP cannot tell you a machine
answered — the call connects either way. The heuristic: if nobody has made a
single sound by the end of the opening, leave a compact recorded message with
the hazard, the action, and 112 / 108 / 1078, then hang up. A human who finally
speaks up mid-message gets the conversation instead.

**What I learned**

That the interesting problem in outbound isn't telephony, it's consent. The
technical work was a few hours; the design work was all in what the agent does
when someone says *no*, and in making sure a warning meant to protect people
doesn't sound exactly like the fraud calls they've been trained to hang up on.

The other lesson was that SIP tells you exactly what is wrong if you read the
number. Getting the first call to connect went `404` → `488` → answered:
**404** because the account existed but no device was registered on it, and
**488** because the trunk offered plain RTP to an app that requires encrypted
media. Two rejections that look identical from the outside — a phone that never
rings — and have nothing to do with each other. Which is the whole argument for
classifying SIP status codes instead of collapsing them into "call failed".

And the first successful call exercised a path I had written but not expected to
see: silence all through the opening, so the agent began leaving a voicemail —
then a voice partway through the message, so it dropped the recording and
switched to a live conversation. Fifty-three seconds, welfare check logged,
clean hangup.

---

## Outbound calls

Rakshak places calls as well as answering them. Set this up once:

### 1. Get a SIP trunk

<details>
<summary><b>Twilio</b> (a trial account works — you can only call numbers you've verified)</summary>

<br>

1. **Buy a number** — Console → Phone Numbers → Buy a number, with **Voice**
   capability. A trial gives you one free.
2. **Verify the number you'll be calling** — Console → Phone Numbers → Verified
   Caller IDs. On a trial Twilio refuses to call anything else.
3. **Create the trunk** — Console → Elastic SIP Trunking → Trunks → Create.
   Note the **Termination SIP URI** (`something.pstn.twilio.com`).
4. **Create a credential list** — Console → Elastic SIP Trunking → Authentication
   → Credential Lists. Attach it to the trunk under **Termination →
   Authentication**. This username and password are *not* your Account SID and
   Auth Token.
5. **Attach your number** — the trunk's **Numbers** tab.

```env
SIP_PROVIDER=twilio
TWILIO_SIP_TERMINATION_URI=your-trunk.pstn.twilio.com
TWILIO_SIP_USERNAME=your_credential_list_username
TWILIO_SIP_PASSWORD=your_credential_list_password
TWILIO_PHONE_NUMBER=+12015551234
```

</details>

<details open>
<summary><b>Linphone</b> (free, no card, no phone number — what this project uses)</summary>

<br>

1. Register at [linphone.org](https://linphone.org/en/) for a
   `sip:<username>@sip.linphone.org` address.
2. Install the Linphone mobile app and sign in with the same account. Allow
   microphone access. **The app has to be signed in and showing *Connected***
   — a SIP registrar answers `404 Not Found` for an account with no device
   registered on it, so nothing rings.
3. Nothing to change in the app's encryption settings. The trunk is created with
   `media_encryption=SIP_MEDIA_ENCRYPT_ALLOW`, which negotiates SRTP when the
   callee wants it — see the troubleshooting note on `488` below.

```env
SIP_PROVIDER=linphone
LINPHONE_USERNAME=your_linphone_username
LINPHONE_PASSWORD=your_linphone_password
```

Calls go to a SIP username rather than a phone number, so dial
`--to your_linphone_username`. The Linphone app on your phone rings.

> [!NOTE]
> One account is enough — LiveKit authenticates as your account and dials the
> same username, which routes to the device registered on it. If your phone
> never rings, make a second Linphone account for the app and dial *that*
> username instead, keeping the first for the trunk.

</details>

### 2. Register the trunk with LiveKit

```bash
cd backend
uv run python scripts/setup_outbound_trunk.py --save
```

This creates the outbound trunk and writes `SIP_OUTBOUND_TRUNK_ID` into
`.env.local`. `--list` shows what already exists, `--delete ST_xxx` removes one.

### 3. Start the agent worker, then call

The worker has to be running — the dialer only hands it a job.

```bash
# Terminal 1
cd backend
uv run python src/agent.py dev
```

```bash
# Terminal 2
cd backend
uv run python scripts/call.py \
  --to +919876543210 \
  --alert flood \
  --name "सुनीता देवी" \
  --district "दरभंगा" \
  --village "कमतौल"
```

Your phone rings, Rakshak opens with who/why/how-to-stop, delivers the alert,
works through the welfare checklist one question at a time, and logs the outcome.

### Alerts

```bash
uv run python scripts/call.py --list-alerts
```

| Key | Severity | Hazard |
|---|---|---|
| `flood` | critical | बाढ़ |
| `dam_release` | critical | बाँध से पानी छोड़ा जाना |
| `cyclone` | critical | चक्रवात |
| `landslide` | critical | भूस्खलन |
| `earthquake_aftershock` | warning | भूकंप के बाद के झटके |
| `heatwave` | warning | लू |
| `welfare_check` | advisory | हाल-चाल — the follow-up call |

### Calling a whole district

```bash
uv run python scripts/call.py --csv households.example.csv --alert cyclone
```

```csv
phone,name,district,village,notes
+919876543210,सुनीता देवी,दरभंगा,कमतौल,अकेली बुज़ुर्ग महिला
```

Only `phone` is required. Numbers on the do-not-call register are skipped
without dialling.

### Seeing what happened

```bash
uv run python scripts/call.py --report
```

Every attempt, its outcome, whether the alert actually landed, and the
do-not-call register. Phone numbers are masked in the console; the full log is
in `backend/data/call_log.jsonl`, which is gitignored.

> [!TIP]
> Retry gaps are minutes long by design, which is unwatchable in a demo.
> `--retry-delay 5 --max-attempts 2` makes the retry behaviour visible on
> camera. `--dry-run` resolves a whole campaign without dialling anyone.

> [!IMPORTANT]
> The call identifies itself as *"आपदा चेतावनी सेवा"* — this project, not a
> government body. Putting a real authority's name in `ALERT_AUTHORITY_HI` means
> placing automated calls in that authority's voice, so only do it for one that
> has actually authorised the campaign.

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
<summary><b>Outbound call fails with SIP 404 Not Found</b></summary>

<br>

Nothing is registered on the SIP address you're dialling. The account existing
is not enough — a device has to be signed in and holding a registration for the
registrar to have somewhere to route the call.

Open the Linphone app and confirm the account shows **Connected**. If it never
goes green, the account hasn't been activated (Linphone confirms by email or
SMS after signup).

</details>

<details>
<summary><b>Outbound call fails with SIP 488 Not Acceptable Here</b></summary>

<br>

The device is reachable — this is a *media* negotiation failure, not a routing
one. The Linphone app requires encrypted media by default, and a LiveKit
outbound trunk offers plain RTP unless told otherwise, so the callee rejects the
SDP offer and the phone never rings.

Fixed on the trunk rather than the phone, so it works on any handset:

```python
media_encryption=SIPMediaEncryption.SIP_MEDIA_ENCRYPT_ALLOW
```

`scripts/setup_outbound_trunk.py` already sets this. If you built a trunk before
that existed, rebuild it:

```bash
uv run python scripts/setup_outbound_trunk.py --list
uv run python scripts/setup_outbound_trunk.py --delete ST_xxxxxxxx
uv run python scripts/setup_outbound_trunk.py --save
```

</details>

<details>
<summary><b>The dialer says "could not dispatch the agent"</b></summary>

<br>

The worker isn't running, or its `agent_name` doesn't match. The dialer only
hands LiveKit a job — something has to be registered to pick it up.

```bash
uv run python src/agent.py dev   # wait for "registered worker"
```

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

| What | Where | Notes |
|---|---|---|
| **Persona & voice rules** | [`prompts.py`](backend/src/prompts.py) → `BASE_PERSONA` | Shared by both call directions |
| **Inbound triage** | [`prompts.py`](backend/src/prompts.py) → `INBOUND_PROMPT` | Question order, safety guidance |
| **Outbound opening** | [`prompts.py`](backend/src/prompts.py) → `build_opening_script` | The verbatim who / why / how-to-stop |
| **Hazards** | [`outbound/alerts.py`](backend/src/outbound/alerts.py) → `ALERTS` | Add an alert by adding a dict entry |
| **Retry policy** | [`outbound/outcomes.py`](backend/src/outbound/outcomes.py) | `_BASE_RULES` and `_CRITICAL_RULES` |
| **Voice** | [`agent.py`](backend/src/agent.py) → `murf.TTS(voice=...)` | Try `hi-IN-khyati`, `hi-IN-sunaina`, `hi-IN-aman`, `hi-IN-karan`, `hi-IN-samar` — see the [voice library](https://murf.ai/api/docs/voices-styles/voice-library) |
| **Language** | [`agent.py`](backend/src/agent.py) → `deepgram.STT(language=...)` | `"multi"` for Hinglish, `"hi"` for Hindi only |
| **Model** | [`agent.py`](backend/src/agent.py) → `groq.LLM(model=...)` | Any model from [console.groq.com](https://console.groq.com/docs/models) |

The look and feel lives in **[`frontend/app-config.ts`](frontend/app-config.ts)** and
**[`frontend/styles/globals.css`](frontend/styles/globals.css)**.

---

## Project structure

```
murf-livekit-starter/
├── backend/
│   ├── src/
│   │   ├── agent.py               # inbound + outbound sessions, pipeline
│   │   ├── prompts.py             # persona, inbound triage, outbound scripts
│   │   └── outbound/
│   │       ├── alerts.py          # hazard catalogue, household record
│   │       ├── optout.py          # do-not-call register
│   │       ├── outcomes.py        # SIP codes, retry policy, call log
│   │       └── dialer.py          # campaign logic + CLI
│   ├── scripts/
│   │   ├── setup_outbound_trunk.py  # register the SIP trunk with LiveKit
│   │   └── call.py                  # place the calls
│   └── data/                      # call log + opt-out register (gitignored)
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
