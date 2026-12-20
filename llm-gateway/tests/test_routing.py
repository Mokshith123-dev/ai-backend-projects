"""Routing, health, dashboard and validation tests."""

from tests.conftest import chat_payload


def test_health_reports_mock_providers(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    # No API keys in tests: every provider must be a mock.
    assert {p["mode"] for p in body["providers"].values()} == {"mock"}
    assert set(body["providers"]) == {"openai", "anthropic", "ollama"}
    assert "engineering" in body["teams"]


def test_dashboard_serves_html_with_sample_data(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "LLM Gateway" in resp.text
    assert "SAMPLE DATA" in resp.text
    assert "teamChart" in resp.text  # canvas chart, no external assets


def test_chat_defaults_to_openai(client):
    resp = client.post("/v1/chat", json=chat_payload())
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider_used"] == "openai"
    assert body["provider_mode"] == "mock"
    assert body["fallback_used"] is False
    assert body["usage"]["total_tokens"] > 0
    assert body["usage"]["cost_usd_estimate"] > 0
    assert body["latency_ms"] > 0


def test_chat_honours_provider_preference(client):
    resp = client.post("/v1/chat", json=chat_payload(provider="anthropic"))
    assert resp.status_code == 200
    assert resp.json()["provider_used"] == "anthropic"


def test_ollama_is_free(client):
    resp = client.post("/v1/chat", json=chat_payload(provider="ollama"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider_used"] == "ollama"
    assert body["usage"]["cost_usd_estimate"] == 0.0


def test_unknown_team_is_404(client):
    resp = client.post("/v1/chat", json=chat_payload(team="nope"))
    assert resp.status_code == 404
    assert resp.json()["error"] == "unknown_team"


def test_empty_messages_rejected(client):
    resp = client.post("/v1/chat", json={"team": "engineering", "messages": []})
    assert resp.status_code == 422


def test_unknown_provider_rejected(client):
    resp = client.post("/v1/chat", json=chat_payload(provider="cohere"))
    assert resp.status_code == 422
