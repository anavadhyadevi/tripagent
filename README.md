# TripAgent

TripAgent is a local, tool-using assistant for planning day trips with multiple stops. The model chooses what to do next. Python tools own geocoding requests, route optimization, schedule arithmetic, feasibility checks, permissions, and output rendering. A plan is presented as verified only after `check_feasibility` accepts it.

## Setup

Requirements: Python 3.11 or newer. On Windows, run these commands from the project folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
Copy-Item .env.example .env
```

The project installs dependencies in `.venv`; it does not require a global install. The dependency list is in `pyproject.toml`.

### Ollama (default backend)

Install Ollama for Windows using its official installer, then open a terminal and download the default model:

```powershell
ollama pull qwen3
ollama list
```

Ollama must be running at `http://localhost:11434`. If `qwen3` is unavailable, the client tries `llama3.1`. Tool calling quality varies by model; a larger instruction-following model may work better. The request sets `num_ctx` explicitly (default 8192), and the context builder reserves space below that limit.

### Environment

Copy `.env.example` to `.env` and configure:

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_BACKEND` | `ollama` | `ollama`, `anthropic`, or `scripted` |
| `LLM_MODEL` | `qwen3` | Model name; set for Anthropic too |
| `OLLAMA_URL` | `http://localhost:11434` | Local Ollama server |
| `ANTHROPIC_API_KEY` | empty | Required only for Anthropic; keep it in `.env` |
| `TIMEZONE` | `Asia/Kolkata` | Time zone used for trips without offsets |
| `NUM_CTX` | `8192` | Ollama context window |
| `MAX_STEPS` | `12` | Main-agent tool-loop limit |
| `TRAFFIC_BUFFER` | `1.3` | Multiplier applied to raw driving times |
| `ENABLE_REVIEWER` | `false` | Enable the independent read-only Reviewer |
| `MAP_BACKEND` | `live` | Use `live` public services or `fixture` data |
| `CACHE_EXPIRY_SECONDS` | `86400` | Cache expiry setting for live map responses |

`CACHE_EXPIRY_SECONDS` controls the live-provider cache lifetime in both the CLI and Streamlit app.

## Run TripAgent

```powershell
python cli.py
```

The CLI accepts trip requests and revisions in one session. It returns to stdin for clarifying questions and risky-action approvals; the agent loop itself never blocks on input. Safe tools run automatically. An approval denial is returned to the model so it can choose another action.

To use the browser UI:

```powershell
streamlit run app.py
```

The Streamlit page has backend/model, step-limit, traffic-buffer, Reviewer, and map-service settings; chat; pending clarification and approval controls; a tool trace; a timeline table; and a map with numbered route points when the map service returns coordinates. Use the `fixture` map backend for deterministic local data.

## Tests and evaluations

Run the offline test suite:

```powershell
python -m pytest
```

Run the deterministic eval suite and write a timestamped JSON report:

```powershell
python -m evals.run_evals --backend scripted
```

Other runner options:

```powershell
python -m evals.run_evals --backend scripted --case midnight_deadline
python -m evals.run_evals --backend scripted --repeat 3
python -m evals.run_evals --compare evals/reports/old.json evals/reports/new.json
```

`--backend` accepts `scripted`, `ollama`, and `anthropic`. The fixture cases and scripted response descriptions are deterministic checks of the harness and tools; they do not measure model quality. The independent reference solver in `evals/scoring.py` does not import the product optimizer. Reports include verdict, route-optimality, number traceability, safety, steps, tokens, and elapsed time fields. The scripted checks do not consume model tokens.

## Architecture

```mermaid
flowchart TD
    U[CLI or Streamlit user] --> H[Harness: guardrails, context, loop]
    H --> M[Pluggable model client]
    M -->|tool request| R[Validated registry and permission gate]
    R --> T[Deterministic tools]
    T --> P[Fixture or live providers]
    T --> S[Harness state and verified plan]
    R -->|tool result| H
    H -->|pending question or approval| U
    H -->|final plan| V[Optional independent Reviewer]
    S --> L[JSONL trace and external memory]
```

`TripAgent` owns `TripRequest` state. The model cannot pass replacement departure, deadline, stay, or priority values to the optimizer. State changes go through `update_trip` and are validated. `optimize_route` checks all permutations (at most 8 stops), buffers raw driving times, respects opening windows, and uses earliest end arrival as the objective, with waiting as a tie-breaker. `check_feasibility` replays the stored legs and checks required stops, order, windows, and deadline.

Live geocoding uses Nominatim, driving durations use OSRM, and best-effort opening-hours lookups use Overpass. Successful service responses are cached under `.cache/`; requests use a descriptive `User-Agent`, timeouts, retries, and a per-service one-request-per-second limiter. No paid map API key is required.

The optional Reviewer receives the user's messages and answers, the current trip request, the proposed plan, and its own read-only feasibility check. It does not receive the main agent's reasoning. One main agent plus one reviewer is sufficient here because route search and arithmetic are deterministic and do not benefit from another planning model; a separate researcher would duplicate the map-provider tools.

## Course concept to file map

| Concept | Main files |
| --- | --- |
| Harness | `trip_agent/harness/agent.py`, `prompts.py`, `state.py` |
| Tools | `trip_agent/tools/registry.py`, `build_registry.py`, and the individual files in `trip_agent/tools/` |
| Context engineering | `trip_agent/harness/context.py` |
| Human permissions | `trip_agent/harness/permissions.py`, `harness/agent.py` |
| Think-act-observe loop | `trip_agent/harness/agent.py` |
| Logging and tracking | `trip_agent/harness/logger.py` |
| Memory architecture | `trip_agent/memory/store.py`, `memory/data/`, `harness/context.py` |
| Orchestration | `trip_agent/harness/reviewer.py`, `harness/agent.py` |
| Guardrails | `trip_agent/harness/guardrails.py`, `trip_agent/tools/update_trip.py` |
| Evals | `evals/cases.json`, `evals/scoring.py`, `evals/run_evals.py`, `evals/fixtures/` |

## Example scripted run

This is a real output from `python -m evals.scripted_demo`. The fixture LLM response is scripted; it demonstrates the harness and deterministic tools, not the quality of Qwen or another model.

```text
User: Leave College at 10 AM, reach Home by 1 PM, and visit Museum for 30 minutes.
TripAgent (scripted):
Verified plan: feasible
2026-06-02 10:00 depart | College
2026-06-02 10:13 arrive | Museum | stay 30 min | depart 2026-06-02 10:43 | leg 13 min | wait 0 min
2026-06-02 10:56 arrive | Home | leg 13 min
Total 56 min; slack 124 min
Driving mode; traffic buffer x1.3; inter-stop buffer 0 min
I checked the route and the required stop.
```

Run the transcript again with:

```powershell
python -m evals.scripted_demo
```

## Assumptions

- A trip without an explicit date uses today in the configured time zone. Eval fixtures use fixed dates.
- A deadline expressed as `12 AM` or `midnight` means the start of the next calendar date (the end of the departure day). Early-morning clock deadlines before 06:00 roll to the next date when earlier than departure; other earlier deadlines are rejected.
- Stops are must-visit unless explicitly marked optional. A what-if route can omit stops, but the feasibility checker rejects omission of any must-visit stop.
- Place resolution is name-based in the fixtures; live route calls use top geocoding candidates and OSRM driving coordinates.
- Opening windows are local clock strings in `HH:MM`. Overpass returns raw best-effort tags; the app does not currently parse complex weekly OSM opening-hours expressions into a complete calendar.
- Weather is not implemented; it was a stretch goal after the core acceptance checks.

## Limitations and safety

- OSRM's public demo server does not provide live traffic. The configured traffic multiplier is a simple buffer, not a live prediction.
- Nominatim, OSRM, and Overpass are public services with rate limits and availability constraints. Cache entries help repeated and offline-friendly use, but a first uncached lookup needs network access.
- Small local models may misunderstand tool schemas or need more steps; the step limit and guardrails fail closed when a plan is not verified.
- Driving is the only supported travel mode.
- Output and input guardrails reduce mistakes but cannot remove all risk. Keep the human approval gate enabled for overwriting plans or facts and removing/demoting must-visit stops.
- The UI and CLI use public providers by default. `MAP_BACKEND=fixture` supports deterministic offline exploration; the fixtures are examples, not real map data.
