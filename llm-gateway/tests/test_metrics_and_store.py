"""Metrics aggregation and SQLite persistence tests."""

from app.store import SQLiteStore
from tests.conftest import chat_payload


def test_metrics_aggregate_latency_cost_and_teams(client):
    client.post("/v1/chat", json=chat_payload(team="engineering"))
    client.post("/v1/chat", json=chat_payload(team="product", provider="anthropic"))
    client.post("/v1/chat", json=chat_payload(team="product", provider="ollama"))

    metrics = client.get("/metrics").json()
    assert metrics["total_requests"] == 3
    assert metrics["successful_requests"] == 3
    assert metrics["failed_requests"] == 0
    assert metrics["fallback_count"] == 0
    assert metrics["latency_ms"]["avg"] > 0
    assert metrics["latency_ms"]["p95"] >= metrics["latency_ms"]["avg"]
    assert metrics["total_tokens"] > 0
    assert metrics["total_cost_usd_estimate"] > 0
    assert metrics["per_team"]["product"]["requests"] == 2
    assert metrics["per_team"]["engineering"]["requests"] == 1
    assert metrics["per_provider"]["ollama"]["cost_usd_estimate"] == 0.0


def test_metrics_empty_state(client):
    metrics = client.get("/metrics").json()
    assert metrics["total_requests"] == 0
    assert metrics["latency_ms"] == {"avg": 0.0, "p95": 0.0}
    assert metrics["per_team"] == {}


def test_recent_requests_are_logged(client):
    client.post("/v1/chat", json=chat_payload())
    rows = client.get("/requests/recent").json()["requests"]
    assert len(rows) == 1
    assert rows[0]["team"] == "engineering"
    assert rows[0]["provider_used"] == "openai"
    assert rows[0]["status"] == "success"


def test_sqlite_store_persists_across_reopen(tmp_path):
    db_path = str(tmp_path / "gateway.db")
    store = SQLiteStore(db_path)
    store.log_request(team="engineering", provider_used="openai",
                      total_tokens=120, cost_usd=0.001, status="success")
    store.log_fallback("engineering", "openai", "anthropic", "boom")

    reopened = SQLiteStore(db_path)
    usage = reopened.team_usage("engineering")
    assert usage["requests"] == 1
    assert usage["total_tokens"] == 120
    assert reopened.fallback_count() == 1


def test_dotenv_loader_reads_file_but_env_wins(tmp_path, monkeypatch):
    from app.config import _load_dotenv

    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nMOCK_OPENAI_FAILURE_RATE=0.5\nDATABASE_URL=sqlite:///:memory:\n")
    monkeypatch.delenv("MOCK_OPENAI_FAILURE_RATE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///real.db")
    _load_dotenv(str(env_file))
    import os
    assert os.environ["MOCK_OPENAI_FAILURE_RATE"] == "0.5"
    assert os.environ["DATABASE_URL"] == "sqlite:///real.db"  # real env wins
