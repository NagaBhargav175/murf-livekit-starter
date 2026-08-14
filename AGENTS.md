# AGENTS.md

This is a monorepo for a voice AI agent starter, powered by Murf Falcon TTS and LiveKit Agents.

## Repository structure

```
murf-livekit-starter/
├── backend/          # Python voice agent (LiveKit Agents + Murf Falcon TTS)
│   ├── src/agent.py  # Agent entrypoint — pipeline config and silence handling
│   ├── src/prompt.py # Persona, guardrails, escalation script, greeting
│   ├── scripts/      # red_team.py, language_check.py
│   └── tests/        # LLM-judged eval tests
├── frontend/         # Next.js UI (LiveKit Agents UI components)
│   ├── app/          # Pages and API routes
│   ├── components/   # UI components (agents-ui, app, ui)
│   └── app-config.ts # Branding and feature config
├── start_app.sh      # Start all services (macOS/Linux)
└── start_app.ps1     # Start all services (Windows)
```

## Backend

### Tech stack
- **Python 3.10+** with **uv** package manager
- **LiveKit Agents SDK** (`livekit-agents ~1.4`) — voice AI agent framework
- **Murf Falcon** (`livekit-murf`) — text-to-speech
- **Deepgram Nova-3** — speech-to-text
- **Google Gemini** — LLM
- **Silero VAD** + **LiveKit Turn Detector** — voice activity and turn detection

### Key file: `backend/src/agent.py`
This is the single entrypoint. It contains:
- Pipeline config (STT, LLM, TTS, VAD, turn detection)
- `SilenceGuard` — re-prompts a silent caller twice, then closes the call
- `SYSTEM_PROMPT` now lives in `backend/src/prompt.py`, not here
- `Assistant` class — Rakshak, the main agent; tools are added via `@function_tool`
- `my_agent()` — sets up the voice pipeline (STT → LLM → TTS) and connects to LiveKit
- `prewarm()` — pre-loads the Silero VAD model

### Two agents: `backend/src/handoff.py`
There is a second agent. `ShelterSpecialist` (Sharan) answers shelter and live
district weather questions and nothing else; `Assistant` (Rakshak) does
everything else. Rules that matter when changing either:

- **Tool ownership is the routing rule.** `lookup_district_disaster_info` lives
  only on the specialist and `create_escalation` / the memory tools live only on
  Rakshak. Do not add a tool to both — a capability on both agents makes the
  handoff optional, and the model will skip it.
- Handoff happens by a `@function_tool` returning an `Agent`. Returning a bare
  agent means no extra generated turn; returning `(agent, str)` makes the *old*
  agent speak once more first. This code returns bare agents.
- **Never speak from the outgoing agent during a handoff** — not `session.say()`
  in the tool, not a `(agent, str)` return. Returning an Agent makes LiveKit
  drain that activity, and `_pause_scheduling_task` raises `_scheduling_paused`
  *before* waiting for queued speech; while it is up, `on_end_of_turn` discards
  the caller's transcript entirely (it does not reach either agent's chat
  context). Anything spoken on the way out is time the caller is unheard. The
  announcement belongs in the prompt, spoken in the same turn as the tool call,
  which happens before the drain starts. `speak_fixed_line` is for `on_enter` on
  the *incoming* agent only.
- Never `await` a `SpeechHandle` from inside a function tool — the speech is
  queued behind the tool's own turn and would deadlock.
- Instructions and the tools they name travel together. `MEMORY_FIRST_ACTION` is
  appended to the prompt only when memory tools were built; telling the model to
  call a function that is not on its list makes it call a different one.
- `handoff.py` must not import `agent.py`. Handing back uses the
  `CallContext.main_agent` factory that `agent.py` supplies.
- `CallContext` is the shared per-call state. Anything the specialist needs to
  know without re-asking the caller goes on it or through the tool arguments.

### Running the backend
```bash
cd backend
uv sync
uv run python src/agent.py download-files   # first time only
uv run python src/agent.py dev              # development
uv run python src/agent.py console          # terminal-only testing
```

### Environment variables
Copy `backend/.env.example` to `backend/.env.local`. Required keys:
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `MURF_API_KEY`
- `DEEPGRAM_API_KEY`
- `GOOGLE_API_KEY`

### Code style
Uses **ruff** for linting and formatting:
```bash
uv run ruff check .
uv run ruff format .
```
Config is in `pyproject.toml` — 88 char line length, double quotes, space indent.

### Testing
Tests are in `backend/tests/`. They use LiveKit's testing framework with LLM-as-judge evaluation (not mocks). Run with:
```bash
uv run pytest
```
Requires `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET` to be set — the
judge runs through LiveKit inference. `test_analytics.py`, `test_memory.py` and the
structural tests in `test_handoff.py` need no credentials and run offline.

When modifying the system prompt or adding tools, write tests first. Use the existing tests as a pattern — they call `session.run(user_input=...)` and use `.judge()` to evaluate responses.

`test_handoff.py` is the routing table: ten requests with a stated destination,
six of which must stay with Rakshak. Add a case there whenever you change either
prompt's boundary, and remember that a handoff firing too often is as broken as
one that never fires.

**The LLM-judged tests are nondeterministic.** A single red run is not a
regression and a single green run is not a fix. Measure a suspect test over 5–6
runs, and compare against the same test on `main` before concluding you broke it:

```bash
mkdir -p /tmp/base/src && for f in agent prompt tools memory escalation analytics disaster_tool handoff; do
  git show main:backend/src/$f.py > /tmp/base/src/$f.py; done
PYTHONPATH=/tmp/base/src uv run pytest <test> -p no:cacheprovider
```

Known rate: the escalation eval is ~50% and always has been. Everything else
should sit at 5/6 or better; if it does not, it regressed.

Adding to `SYSTEM_PROMPT` takes attention from what is already in it. After any
substantial prompt addition, re-run `test_memory.py` and `test_persona.py` —
those are where crowding shows up first. Day 9 broke both this way: the
returning-caller greeting stopped firing, and the "never refuse empty-handed"
guardrail dropped to 3/6. Both were fixed by *placement*, not by more words —
the recall rule moved to the end of the prompt and became conditional, and the
empty-handed rule moved up into the refusal list it governs.

### Dependencies
Managed via `uv` and defined in `pyproject.toml`. Always use `uv sync` and `uv run` — never `pip install`.

## Frontend

### Tech stack
- **Next.js** (React, TypeScript)
- **pnpm** package manager
- **LiveKit Agents UI** (shadcn-based components)
- **Tailwind CSS**

### Key files
- `frontend/app-config.ts` — branding, feature flags, accent colors, visualizer config
- `frontend/app/page.tsx` — main page
- `frontend/app/api/token/route.ts` — LiveKit token endpoint
- `frontend/components/app/` — app-level logic (welcome view, view controller, theme)
- `frontend/components/agents-ui/` — voice UI components (visualizers, controls, chat)

### Running the frontend
```bash
cd frontend
pnpm install
pnpm dev
```

### Environment variables
Copy `frontend/.env.example` to `frontend/.env.local`. Required:
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `AGENT_NAME` — set to `rakshak` to match the agent registered in `backend/src/agent.py`

### Linting
```bash
pnpm lint         # ESLint
pnpm format:check # Prettier
```

## Common tasks

### Change what the agent does
Edit `SYSTEM_PROMPT` in `backend/src/prompt.py`. It is organised as IDENTITY,
OBJECTIVES, KNOWLEDGE, LANGUAGE, GUARDRAILS, STYLE — keep that structure.
After changing guardrails, re-run `uv run python scripts/red_team.py` from
`backend/` and check the regenerated `RED_TEAM.md`.

### Change the voice
Rakshak's voice is the `voice` argument to `murf.TTS(...)` in `backend/src/agent.py`.
Sharan's is `SPECIALIST_VOICE` in `backend/src/handoff.py`. Keep them audibly
different — the caller is told about the handoff, but the voice is what makes them
believe it. Browse voices at https://murf.ai/api/docs/voices-styles/voice-library.

### Add a tool to an agent
Decide which agent owns it first, and give it to exactly one. Rakshak's tools are
assembled in `Assistant.__init__` in `backend/src/agent.py`; the specialist's are
the `tools=[...]` list in `ShelterSpecialist.__init__` in `backend/src/handoff.py`.
Follow the existing builder pattern (`build_memory_tools`, `build_escalation_tools`)
when a tool needs per-call state. Import `function_tool` and `RunContext` from
`livekit.agents`. The docstring is not documentation — it is the instruction the
model reads when deciding whether to call it.

### Change when a handoff fires
Edit the `transfer_to_shelter_specialist` docstring in `backend/src/handoff.py` and
the HANDOFF section of `SYSTEM_PROMPT`, then add the new case to the routing table
in `backend/tests/test_handoff.py` — including a nearby case that must *not* move.

### Switch the LLM
Replace the `llm=google.LLM(...)` call in `agent.py` (currently Gemini 2.5 Flash
with `thinking_budget=0` for voice latency). For OpenAI: install `livekit-agents[openai]`, set `OPENAI_API_KEY`, import `openai` from `livekit.plugins`, and use `openai.LLM(...)`.

### Change frontend branding
Edit `frontend/app-config.ts` — company name, page title, logo paths, accent colors, button text, visualizer type.

## Documentation references

- Murf Falcon TTS: https://murf.ai/api/docs/text-to-speech/streaming
- Murf Voice Library: https://murf.ai/api/docs/voices-styles/voice-library
- LiveKit Agents SDK: https://docs.livekit.io/agents
- LiveKit Agents UI: https://livekit.io/ui
- Deepgram STT: https://developers.deepgram.com
