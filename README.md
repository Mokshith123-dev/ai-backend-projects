# AI Backend Projects

![AI Backend Projects](docs/images/banner.png)

[![CI](https://github.com/Mokshith123-dev/ai-backend-projects/actions/workflows/ci.yml/badge.svg)](https://github.com/Mokshith123-dev/ai-backend-projects/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)
![Tests](https://img.shields.io/badge/tests-85%20passing-brightgreen)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED)

Three AI backend projects built with Python and FastAPI — the infrastructure
work behind modern AI products: an LLM gateway with smart fallbacks, a RAG
pipeline with hybrid search and cited answers, and a multi-agent workflow
system with human escalation.

> **Honest scope:** These are original learning/demo portfolio projects with
> sample data. Everything runs and tests **without paid API keys** using
> mock/local providers; real OpenAI/Anthropic/Ollama integrations are
> optional, behind environment variables, and clearly labelled in each
> project. No employer code or data is included, and no production usage is
> claimed.

## Results

| Metric | Result |
| --- | --- |
| Total tests | **85 passing** (28 + 29 + 28) |
| API keys needed to run/test | **None** |
| RAG evals (sample Q&A) | Faithfulness 1.00 · Answer relevance 0.99 · Context precision 0.67 |
| LLM gateway | Automatic provider failover, per-team budgets, rate limits, circuit breakers |
| Multi-agent | Planner → Researcher → Writer → Reviewer, human escalation on low confidence |

## Projects

| # | Project | What it does | Stack highlights |
| --- | --- | --- | --- |
| 1 | [LLM Gateway with Smart Fallbacks](llm-gateway/) | One proxy every LLM call runs through: per-team budgets, token-bucket rate limits, automatic provider failover, metrics | FastAPI, Redis-optional rate limiting, OpenTelemetry-style metrics, mock OpenAI/Anthropic/Ollama providers |
| 2 | [RAG Pipeline with Hybrid Search](rag-hybrid-search/) | Answers questions over company docs with grounded, cited sources | Chunking, TF-IDF dense + BM25 hybrid retrieval, reranking, Ragas-style evals, pgvector/Qdrant-ready design |
| 3 | [Multi-Agent Workflow System](multi-agent-workflow/) | Agents that plan, call tools, remember context, and hand off to a human when unsure | Agent orchestration, tool calls, SQLite/PostgreSQL memory, queue pattern, human approval flow |

## Screenshots (sample data)

### LLM Gateway dashboard
![LLM Gateway dashboard](llm-gateway/docs/images/dashboard.png)

### RAG hybrid search dashboard
![RAG dashboard](rag-hybrid-search/docs/images/dashboard.png)

### Multi-agent workflow dashboard
![Multi-agent dashboard](multi-agent-workflow/docs/images/dashboard.png)

## Quick start

Each project runs independently:

```bash
cd llm-gateway            # or rag-hybrid-search / multi-agent-workflow
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Or run all three with Docker Compose (ports 8001, 8002, 8003):

```bash
docker compose up --build
```

Run all tests:

```bash
for p in llm-gateway rag-hybrid-search multi-agent-workflow; do
  (cd $p && python -m pytest -q)
done
```

## Skills demonstrated

- **Backend:** Python, FastAPI, REST APIs, Pydantic, async-friendly design
- **AI/GenAI:** LLM provider integration & failover, prompt routing, RAG,
  embeddings/TF-IDF, BM25, reranking, evals, multi-agent orchestration,
  tool calling, human-in-the-loop
- **Data:** PostgreSQL/SQLite, Redis patterns (rate limiting, queues),
  vector-search design (pgvector/Qdrant)
- **Engineering:** Docker, docker-compose, GitHub Actions CI, pytest,
  observability/metrics, budgets & cost tracking, circuit breakers

## Author

**Venumadhavi Jarugulla** — Python Backend Developer, Hyderabad, India.
Django, Flask, FastAPI, AWS, microservices, REST APIs, AI/ML automation.

- LinkedIn: https://www.linkedin.com/in/venumadhavi-jarugulla-442001447/
- GitHub: https://github.com/Mokshith123-dev
- Also see: [GeoVision Automation Framework](https://github.com/Mokshith123-dev/geovision-automation-framework)
