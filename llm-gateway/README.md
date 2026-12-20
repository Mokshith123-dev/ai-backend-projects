# LLM Gateway with Smart Fallbacks

A FastAPI proxy that every LLM call runs through — with **per-team budgets**,
**token-bucket rate limits**, and **automatic provider failover**
(OpenAI → Anthropic → Ollama).

> **Honest scope:** This is a learning / portfolio demo project by
> **Venumadhavi Jarugulla**, a Python Backend Developer based in Hyderabad who
> is learning AI backend engineering. It is **not** a production system and
> makes no production claims. Providers are **mocks by default**, so it runs
> and tests with **no paid API keys and no cost**. Real OpenAI / Anthropic /
> Ollama calls are implemented behind environment variables and stay off
> unless explicitly enabled. Dashboard figures marked "sample data" are
> sample data.

![Architecture](docs/images/architecture.png)

![Dashboard (sample data)](docs/images/dashboard.png)

## Why a gateway?

When several teams call LLM APIs directly, nobody can answer "which team
spent what?", one team's burst can exhaust a shared quota, and a provider
outage breaks every caller at once. A gateway puts one controlled path in
front of all providers:

1. **Rate limit** — token bucket per team (per API key if one is sent).
2. **Budget check** — monthly token + estimated-cost budget per team;
   requests are rejected with `403` at/over budget and flagged with
   `budget_warning` from 80% usage.
3. **Routing + smart fallback** — the caller's preferred provider first;
   on failure or timeout the request automatically falls through to the
   next provider, and the fallback event is logged.
4. **Circuit breaker** — after repeated failures a provider is skipped
   for a cooldown period instead of being hammered.
5. **Usage logging** — every request (tokens, estimated cost, latency,
   provider used, fallback or not) is stored for metrics and per-team
   usage reporting.

## Quick start (no API keys)

```bash
cd llm-gateway
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open:

- Dashboard: <http://localhost:8000/> (sample data until the first request;
  it has buttons to send demo requests, including a forced-failure one)
- API docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/health>

Docker:

```bash
docker build -t llm-gateway .
docker run -p 8000:8000 llm-gateway
```

## API examples

Normal request (routed to the preferred provider):

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{
        "team": "engineering",
        "provider": "openai",
        "messages": [{"role": "user", "content": "Explain token buckets in one line."}]
      }'
```

See failover on demand — the demo header forces OpenAI to fail for this
request, so the gateway falls back to Anthropic:

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-Demo-Fail: openai" \
  -d '{
        "team": "engineering",
        "provider": "openai",
        "messages": [{"role": "user", "content": "Explain token buckets in one line."}]
      }'
```

Actual response from the mock providers:

```json
{
  "team": "engineering",
  "provider_used": "anthropic",
  "provider_mode": "mock",
  "model": "claude-3-5-haiku-latest",
  "content": "[mock-anthropic] This is a simulated reply to: \"Explain token buckets in one line.\"",
  "usage": {
    "prompt_tokens": 13,
    "completion_tokens": 21,
    "total_tokens": 34,
    "cost_usd_estimate": 9.44e-05
  },
  "latency_ms": 538.0,
  "fallback_used": true,
  "attempts": [
    {"provider": "openai", "status": "failed", "error": "openai unavailable (demo header)"},
    {"provider": "anthropic", "status": "success"}
  ],
  "budget_warning": false,
  "budget_cost_percent_used": 0.0
}
```

Metrics and per-team usage:

```bash
curl http://localhost:8000/metrics
curl http://localhost:8000/teams/engineering/usage
curl http://localhost:8000/teams
curl http://localhost:8000/health
```

`GET /metrics` returns total/successful/failed requests, `fallback_count`,
latency `avg` and `p95`, total tokens, total estimated cost, and
`per_team` / `per_provider` breakdowns plus circuit-breaker state.

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Self-contained dashboard (charts + tables, sample data until first request) |
| `GET` | `/health` | Status, provider modes, circuit-breaker state |
| `POST` | `/v1/chat` | Chat through the gateway (`team`, optional `provider`/`model`, `messages`) |
| `GET` | `/metrics` | Latency avg/p95, cost estimate, fallback count, per-team/provider usage |
| `GET` | `/teams` | Usage + budget for every team |
| `GET` | `/teams/{team}/usage` | One team's usage vs. budget |
| `GET` | `/requests/recent` | Most recent logged requests |

Error responses: `404 unknown_team`, `403 budget_exceeded`,
`429 rate_limited` (with `Retry-After`), `502 all_providers_failed`
(with the per-provider `attempts` list), `422` for invalid payloads.

### Default teams

| Team | Monthly budget | Token budget | Rate limit (burst / refill) |
|---|---|---|---|
| `engineering` | $50 | 2,000,000 | 30 / 2 per sec |
| `product` | $25 | 1,000,000 | 20 / 1 per sec |
| `support` | $10 | 500,000 | 15 / 1 per sec |

Teams are defined in `app/config.py` (`default_teams()`).

## How it works

- **Providers** (`app/providers.py`) — `MockOpenAIProvider`,
  `MockAnthropicProvider`, `MockOllamaProvider` simulate latency and
  failures. Failure injection for demos/tests: `fail_next`,
  `timeout_next`, `always_fail`, a configurable `failure_rate`
  (`MOCK_*_FAILURE_RATE`), or the `X-Demo-Fail` request header.
  `Real*Provider` classes call the actual APIs with `httpx` and are only
  constructed when `USE_REAL_PROVIDERS=true` **and** the matching key is
  set — a key alone never triggers spending.
- **Tokens & cost** (`app/tokens.py`) — estimated at ~4 chars/token with a
  small static price table (Ollama = free/local). Every cost figure is
  labelled an *estimate*; a production gateway would use provider-reported
  usage and current pricing.
- **Budgets** (`app/budgets.py`) — pure, unit-tested decision function.
  A request is rejected if the team is at/over budget or the estimated
  prompt alone would exceed the remainder; usage ≥ 80% sets
  `budget_warning`.
- **Rate limiting** (`app/rate_limit.py`) — in-memory token bucket per
  team/API key by default. With `REDIS_URL` set (and `pip install redis`)
  a Redis Lua-script bucket shares limits across replicas, falling back
  to in-memory if Redis is unreachable. The Redis path is implemented but
  not covered by the test-suite (no Redis in the demo environment).
- **Fallbacks & circuit breaker** (`app/gateway.py`) — preferred provider
  first, then the remaining providers in order; each failure/timeout is
  logged to `fallback_events`. After `CIRCUIT_FAILURE_THRESHOLD`
  consecutive failures the breaker opens for `CIRCUIT_COOLDOWN_SECONDS`,
  then allows a half-open trial.
- **Storage** (`app/store.py`) — SQLite by default
  (`data/gateway.db`); set `DATABASE_URL=postgresql://...` (with
  `pip install "psycopg[binary]"`) for PostgreSQL. The Postgres path is
  implemented behind the same interface but not exercised by tests.

## Configuration

Copy `.env.example` to `.env` to change defaults (a tiny built-in loader
reads it; real environment variables win). Nothing is required.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/gateway.db` | SQLite path or `postgresql://...` |
| `USE_REAL_PROVIDERS` | `false` | Enable real API calls (needs keys below) |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | — | Only used when real mode is on |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server |
| `REDIS_URL` | — | Optional shared rate limiting |
| `CIRCUIT_FAILURE_THRESHOLD` | `3` | Failures before the breaker opens |
| `CIRCUIT_COOLDOWN_SECONDS` | `30` | Breaker open duration |
| `MOCK_*_FAILURE_RATE` | `0.0` | Simulated mock failure probability |

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

28 tests, all passing, no network or API keys. They cover routing and
provider preference, fallback on failure/timeout/demo-header, the
all-providers-failed `502`, circuit-breaker open/half-open/close, budget
enforcement (cost and token) and the 80% warning, per-team rate limiting
with `429` + `Retry-After`, token-bucket refill, metrics aggregation
(avg/p95, per-team/provider), and SQLite persistence across reopen.
Tests inject an in-memory store and mock providers through the
`create_app()` factory, using FastAPI's `TestClient`.

Regenerate the README images (Pillow):

```bash
python scripts/generate_images.py
```

## Project structure

```
llm-gateway/
├── app/
│   ├── main.py        # FastAPI app factory + routes
│   ├── gateway.py     # routing, fallbacks, circuit breaker, metrics
│   ├── providers.py   # mock + optional real OpenAI/Anthropic/Ollama
│   ├── budgets.py     # per-team budget decisions
│   ├── rate_limit.py  # token bucket (in-memory / Redis optional)
│   ├── store.py       # SQLite request logging (PostgreSQL optional)
│   ├── tokens.py      # token + cost estimation
│   ├── config.py      # settings, teams, .env loading
│   ├── schemas.py     # request validation
│   └── dashboard.py   # self-contained dashboard HTML/JS
├── tests/             # pytest + TestClient (28 tests)
├── scripts/generate_images.py
├── docs/images/       # architecture.png, dashboard.png (sample data)
├── requirements.txt / requirements-dev.txt
├── .env.example
└── Dockerfile
```

## Skills demonstrated

- FastAPI application design (app factory, dependency injection for tests,
  Pydantic validation, structured error responses)
- LLM platform patterns: provider abstraction, model routing, failover
  chains, circuit breakers, timeouts
- Cost governance: token estimation, per-team budgets, usage accounting
- Rate limiting with the token-bucket algorithm (+ Redis variant)
- Observability basics: request/fallback logging, latency percentiles,
  per-team/provider metrics, a live dashboard
- Testing without paid services: mock providers with failure injection,
  in-memory storage, `TestClient`
- Packaging: Docker, environment-based config, honest documentation

## Limitations / what production would need

- Mock replies are simulated; real-provider code paths are opt-in and
  untested against live APIs in this demo.
- Token/cost figures are estimates, not provider-reported usage.
- No authentication/authorization beyond an optional API-key rate-limit
  bucket key; no streaming responses; budgets are checked against logged
  usage, not reserved in advance; single-process in-memory state unless
  Redis/PostgreSQL are configured.
- Redis and PostgreSQL paths are implemented but not covered by tests.

Built as Project 1 of an AI backend portfolio — learning in the open,
with the demo parts labelled as demo parts.
