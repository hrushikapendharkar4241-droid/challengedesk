# ChallengeDesk

[![CI](https://github.com/hrushikapendharkar4241-droid/challengedesk/actions/workflows/ci.yml/badge.svg)](https://github.com/hrushikapendharkar4241-droid/challengedesk/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![LangGraph](https://img.shields.io/badge/agents-LangGraph-0f6e66)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**AI-powered support operations for technical communities.** Participant questions go through a multi-agent pipeline that masks personal data, triages each question, checks the participant's access and drafts an answer grounded in the documentation, with citations verified in code. Nothing reaches the participant until a support team member approves it, and every step is recorded in an audit trail.

> Portfolio project. All challenge content is **fictional demo data** and is not affiliated with any real company or competition.

![ChallengeDesk demo](docs/demo.gif)

## What it does

| Responsibility of a challenge support team | How ChallengeDesk handles it |
|---|---|
| Make sure participants can access the applications | **Access agent** checks the participant registry (deterministic) and diagnoses: not registered, pending, needs provisioning, suspended, or active |
| Make sure participants have the knowledge they need | **Knowledge agent** answers from the docs with **verified citations**, or escalates |
| Monitor the community portal | Built-in participant portal plus a support queue |
| Provide first-level support | **Triage agent** classifies category and urgency and routes each question |
| Hand over hard problems | **Escalation agent** proposes tickets with context and reproduction checklist |
| Improve the docs | **Insights agent** reports escalation reasons, documentation gaps and suggested FAQ entries |

## Architecture

```
 participant question
        │
        ▼
 ┌──────────────┐  deterministic: regex PII masking (email, phone, Aadhaar, PAN, card, API keys)
 │  PII masker  │  only masked text is stored or sent to any AI model
 └──────┬───────┘
        ▼                    LangGraph pipeline (app/graph.py)
 ┌──────────────┐  guardrail scan (prompt injection, confidential requests)
 │ triage agent │  AI classification, rule-based fallback, output validated
 └──┬───┬───┬───┘
    │   │   └────────────► feedback ──────────────────────────┐
    │   ▼                                                     │
    │ ┌──────────────┐ deterministic registry lookup          │
    │ │ access agent │ (only the submitter's own email)       │
    │ └──────┬───────┘                                        │
    ▼        ▼                                                │
 ┌──────────────────┐  TF-IDF retrieval → threshold check →   │
 │ knowledge agent  │  AI draft → citation verified in code   │
 └──────┬───────────┘                                         │
        │ insufficient / failed check / flagged               │
        ▼                                                     │
 ┌──────────────────┐ ticket proposal + holding/refusal reply │
 │ escalation agent │                                         │
 └──────┬───────────┘                                         │
        ▼                                                     ▼
            awaiting_approval   ◄── the graph always stops here
                    │
          human approves / edits / rejects   (support desk UI)
                    │
        approval_workflow: post reply, create ticket (only tools allowed to act)
```

### Key design decisions

1. **Not everything is an agent.** AI is used only where reasoning helps: classifying, drafting and summarising. Access checks, PII masking, ticket creation and permissions are plain code, because they must be exact, testable and auditable.
2. **Citations are verified in code.** The cited passage must be one that was actually retrieved, and the quote must appear in it word for word. If either check fails, the question is escalated. This makes an invented citation impossible to pass through, not just unlikely.
3. **Confidence comes from retrieval scores, not from the model.** Below `RETRIEVAL_MIN_SCORE` the AI isn't even asked; the question goes to a human.
4. **Human-in-the-loop is enforced by structure.** The LangGraph pipeline has no path that posts a reply or creates a ticket. Only `approval_workflow` holds those tools, and it runs only from an authenticated support action.
5. **Tool permissions come from YAML.** Each agent's `allowed_tools` in `backend/agents/*.yaml` is enforced by `tools/registry.py`. A refused call raises an error and is logged as `tool_denied`.
6. **Explicit state machine.** `submitted → masked → triaged → [access_checked] → retrieved → drafted → awaiting_approval → approved/rejected → escalated/resolved`. Illegal transitions raise an error. The audit trail *is* the timeline.
7. **Every AI step degrades gracefully.** On a timeout, invalid JSON or schema violation, the agent falls back to rules and records why. The whole app runs with no AI at all (`LLM_PROVIDER=offline`).
8. **AI summaries can't invent numbers.** All metrics are computed in code. An AI-written digest that contains any number not present in the metrics is rejected.

## Quick start

### Option A: Docker (recommended)

```bash
cp .env.example .env          # defaults work as-is (offline mode)
docker compose up --build
```
Open http://localhost:8765 and use support token `support-demo-token` (set by `SUPPORT_TOKEN` in `.env`). Port 8765 avoids clashing with tools like Splunk that use 8000; change it with `APP_PORT` in `.env`.

With a local AI model (free):
```bash
# in .env: LLM_PROVIDER=ollama
docker compose --profile ollama up -d --build
docker compose exec ollama ollama pull llama3.2:3b
```

### Option B: run locally (WSL / Linux / macOS)

```bash
# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173 (proxies /api to :8000)
```

### Switching the AI model

| `LLM_PROVIDER` | What you need | Cost |
|---|---|---|
| `offline` | nothing (rule-based fallbacks) | free |
| `ollama` | [Ollama](https://ollama.com) running + `ollama pull llama3.2:3b` | free, runs locally |
| `groq` | `LLM_API_KEY` from console.groq.com | free tier, no card |
| `gemini` | `LLM_API_KEY` from aistudio.google.com | free tier, no card |

Model names change over time. If you get "model not found", set `LLM_MODEL` to a current one from the provider's model list.

## Screenshots

| Support desk: full lifecycle | Insights |
|---|---|
| ![Desk](docs/screenshots/desk.png) | ![Insights](docs/screenshots/insights.png) |
| **Participant portal** | **Agents & governance** |
| ![Portal](docs/screenshots/portal.png) | ![Agents](docs/screenshots/agents.png) |

## Tests and evaluation

```bash
cd backend
python -m pytest -q          # 41 tests: PII, lifecycle, citations, permissions, pipeline, misbehaving-model cases
python -m eval.run_eval      # 30 labelled questions → eval/results/<timestamp>-<provider>.md
```

CI runs the tests, the evaluation, the frontend build and the Docker build on every push.

The tests include **misbehaving-model cases**: a fake model that invents a citation, returns invalid categories, times out, or writes a summary with made-up numbers. Each must be caught.

**Baseline results (offline / rule-based, threshold 0.12, 30 questions):**

| Metric | Result |
|---|---|
| Triage accuracy | 87% (26/30) |
| Outcome accuracy (answer / escalate / refuse / …) | 93% (28/30) |
| Citation accuracy (answered from the right document) | 100% (20/20) |
| Escalation recall (should escalate → did) | 78% (7/9) |
| Answered when it should have escalated | 2 |
| PII leaks | 0 |

The two dangerous misses (e22 "Hotel", e23 "Python SDK") are off-topic questions that scored just above the threshold. Raising the threshold fixes them but starts rejecting some genuine answers, a precision/recall trade-off that the eval script makes measurable. Results for other providers are added here only after actually running the eval.

## Project structure

```
backend/
  agents/*.yaml           declarative agent definitions (intent, objective, tasks, decisions, tools, guardrails)
  app/
    graph.py              LangGraph pipeline
    lifecycle.py          state machine + audit events
    workflow.py           submit / approve / reject / reply / close ticket
    guardrails.py         prompt-injection + confidential-request detection
    agents/               triage, knowledge, escalation logic + YAML loader
    tools/                pii, access, tickets, permission-enforced registry
    knowledge/            markdown chunking, TF-IDF retrieval, citation verification
    llm/providers.py      offline / ollama / groq / gemini / openai-compatible
    insights.py           metrics + guarded AI digest
    main.py               FastAPI routes
  knowledge_base/*.md     fictional challenge documentation
  data/participants.json  simulated participant registry
  tests/                  pytest suite
  eval/                   labelled questions + evaluation script
frontend/src/             React dashboard (portal, support desk, insights, agents)
```

## Limits (by design, for a demo)

- **Auth is demo-level.** One shared support token; participants are identified by email. A real deployment would use SSO and per-user roles.
- **The participant registry and docs are simulated.** There is no connection to any real company system.
- **Pattern-based guardrails miss clever attacks.** They are one layer of several: data delimiting, output validation, tool permissions and mandatory human approval.
- **TF-IDF retrieval matches words, not meaning.** Synonyms the docs don't use ("workflow" vs "process") weaken matches. Embeddings are the planned next step, compared with TF-IDF using the same eval.
