# Multi-Agent Workflow System

**Project 3 of an AI backend portfolio — by Venumadhavi Jarugulla, Python Backend Developer (Hyderabad).**

A multi-agent system where specialised agents **plan, call tools, remember context, and hand off to a human when unsure** — built to learn how agent orchestration works under the hood.

> **Honest scope:** This is a learning/demo project. The agent core is **deterministic rule/template-based logic**, so it runs and tests **without any paid API keys** and always gives the same output for the same input. It is not a production AI system and makes no production claims. Optional OpenAI / Anthropic / LangGraph integration points are clearly labelled (`app/llm.py`) so a real LLM can be swapped in later without changing the interfaces. All data is sample data.

![Architecture](docs/images/architecture.png)

![Dashboard (sample data)](docs/images/dashboard.png)

## How it works

| Agent | Job |
|---|---|
| **Planner** | Detects the task type (research report / ticket triage / data summary / general) and breaks the goal into steps |
| **Researcher** | Calls tools: searches the sample knowledge base, runs the safe calculator, looks up sample datasets |
| **Writer** | Drafts the output from the research, citing sources (classifies ticket priority for triage tasks) |
| **Reviewer** | Scores confidence; **escalates to a human** when confidence is low or the task is sensitive (refund, payment, delete, …) |
| **Human** | Approves (workflow completes) or rejects via the approval endpoint / dashboard escalation queue |

Shared state (steps, agent messages, context, confidence) is persisted after every agent, so the dashboard can show a full **agent timeline**. Jobs go through an **in-memory queue with retries and a dead-letter list** — the same payload/retry policy would carry over to Celery + Redis.

## Quick start

```bash
cd multi-agent-workflow
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- Dashboard: http://127.0.0.1:8000/
- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

No API keys, no external services — SQLite memory is created automatically (`workflows.db`).

### Docker

```bash
docker build -t multi-agent-workflow .
docker run -p 8000:8000 multi-agent-workflow
```

## API examples (curl)

```bash
# 1. Research report (completes automatically)
curl -X POST http://127.0.0.1:8000/workflows -H 'Content-Type: application/json' \
  -d '{"goal": "Write a research report on multi-agent workflow systems and RAG"}'

# 2. Ticket triage (Planner detects task type, Writer classifies P1)
curl -X POST http://127.0.0.1:8000/workflows -H 'Content-Type: application/json' \
  -d '{"goal": "Triage this support ticket: production API is down and customers cannot log in (urgent bug)"}'

# 3. Data summary (Researcher calls data_lookup + calculator tools)
curl -X POST http://127.0.0.1:8000/workflows -H 'Content-Type: application/json' \
  -d '{"goal": "Summarise the sample sales revenue data by quarter and calculate total revenue 120000+145000+138000+172000"}'

# 4. Sensitive task -> paused as awaiting_human
curl -X POST http://127.0.0.1:8000/workflows -H 'Content-Type: application/json' \
  -d '{"goal": "Approve a refund payment and delete the customer account permanently"}'

# List workflows / escalation queue
curl http://127.0.0.1:8000/workflows
curl 'http://127.0.0.1:8000/workflows?status=awaiting_human'

# Inspect one workflow (status, steps, agent timeline, tool calls)
curl http://127.0.0.1:8000/workflows/<id>

# Human approval (resumes & completes) or rejection
curl -X POST http://127.0.0.1:8000/workflows/<id>/approve \
  -H 'Content-Type: application/json' \
  -d '{"approved": true, "reviewer_note": "Verified with finance"}'
```

Sample tasks also live in `data/sample_tasks.json`; the sample knowledge base is `data/knowledge_base.json`.

## Configuration (`.env.example`)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./workflows.db` | Set `postgresql://…` for PostgreSQL (needs `pip install "psycopg[binary]"`) |
| `CONFIDENCE_THRESHOLD` | `0.60` | Below this, the Reviewer escalates to a human |
| `MAX_RETRIES` | `3` | Queue worker retries before dead-lettering a job |
| `QUEUE_BACKEND` / `REDIS_URL` | `memory` | Documented Redis/Celery swap point (see below) |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | _(unset)_ | Optional LLM steps — **not required** |

## Optional upgrades (documented, not required)

- **LLM agents:** replace a template step in `app/agents.py` with an OpenAI/Anthropic call, or model the four agents as **LangGraph** nodes with shared state and a human-in-the-loop interrupt. See `app/llm.py`.
- **Vector memory:** embed the knowledge base and store it in **Chroma**; swap keyword search in `app/tools.py:search_knowledge_base` for semantic retrieval.
- **PostgreSQL:** set `DATABASE_URL=postgresql://…` (store code already branches on it).
- **Redis / Celery queue:** replace `app/queue_worker.py`'s in-memory queue with a Celery task that calls `WorkflowEngine._run_workflow(workflow_id)`; retries/dead-letter map to Celery retry policy.

## Tests

```bash
python -m pytest tests -q
# 28 passed
```

Coverage: task-type detection & planning, knowledge-base search, safe calculator (including rejecting unsafe expressions), data lookup, tool calls, writer drafting/priority classification, reviewer confidence + escalation triggers (sensitive task, no sources), end-to-end workflow, SQLite memory persistence across reopen, approval/rejection flow, queue processing/retries/dead-letter, and the full HTTP API (health, dashboard, create/list/get/approve, 404/409).

## Project structure

```
multi-agent-workflow/
├── app/
│   ├── main.py             # FastAPI endpoints + dashboard route
│   ├── agents.py           # Planner, Researcher, Writer, Reviewer
│   ├── tools.py            # KB search, safe calculator, data lookup
│   ├── workflow_engine.py  # orchestration + escalation + approval
│   ├── queue_worker.py     # in-memory queue, retries, dead-letter
│   ├── db.py               # shared memory (SQLite default, PostgreSQL optional)
│   ├── dashboard.py        # self-contained dashboard HTML
│   ├── config.py           # env-based settings
│   └── llm.py              # OPTIONAL LLM integration points (labelled)
├── data/                   # sample knowledge base + sample tasks
├── tests/                  # pytest suite (28 tests)
├── scripts/generate_images.py
├── docs/images/            # architecture.png, dashboard.png (sample data)
├── requirements.txt  .env.example  Dockerfile
```

## Skills demonstrated

- **Agent orchestration:** planner/researcher/writer/reviewer pattern, shared state, agent message timeline
- **Tool calling:** typed tool functions with recorded inputs/outputs; safe expression evaluation (AST, no `eval`)
- **Human-in-the-loop:** confidence scoring, sensitive-action detection, escalation queue, approval workflow
- **Backend engineering:** FastAPI + Pydantic validation, modular clean code, SQLite/PostgreSQL persistence layer, job queue with retries & dead-letter handling, Docker, env-based config
- **Testing:** 28 pytest tests across agents, tools, memory, queue, escalation, and HTTP API — all passing with no external services
- **Honest AI learning:** deterministic core that mirrors LLM-agent interfaces, with clearly labelled upgrade paths to OpenAI/Anthropic/LangGraph, Chroma vector memory, and Celery/Redis
