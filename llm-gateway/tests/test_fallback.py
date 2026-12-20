"""Smart fallback + circuit-breaker tests (failure injection)."""

from tests.conftest import build_client, chat_payload


def test_fallback_when_primary_fails(client, gateway):
    gateway.providers["openai"].fail_next = 1
    resp = client.post("/v1/chat", json=chat_payload(provider="openai"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider_used"] == "anthropic"  # next in fallback order
    assert body["fallback_used"] is True
    assert [a["status"] for a in body["attempts"]] == ["failed", "success"]
    assert client.get("/metrics").json()["fallback_count"] == 1


def test_fallback_on_timeout(client, gateway):
    gateway.providers["openai"].timeout_next = 1
    resp = client.post("/v1/chat", json=chat_payload(provider="openai"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider_used"] == "anthropic"
    assert "timed out" in body["attempts"][0]["error"]


def test_fallback_via_demo_header(client):
    resp = client.post(
        "/v1/chat", json=chat_payload(provider="openai"),
        headers={"X-Demo-Fail": "openai,anthropic"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider_used"] == "ollama"
    assert body["fallback_used"] is True


def test_all_providers_fail_returns_502(client, gateway):
    for provider in gateway.providers.values():
        provider.always_fail = True
    resp = client.post("/v1/chat", json=chat_payload())
    assert resp.status_code == 502
    body = resp.json()
    assert body["error"] == "all_providers_failed"
    assert len(body["attempts"]) == 3
    metrics = client.get("/metrics").json()
    assert metrics["failed_requests"] == 1
    assert metrics["fallback_count"] == 2  # openai->anthropic, anthropic->ollama


def test_circuit_breaker_opens_and_skips_provider():
    client, gateway = build_client(
        circuit_failure_threshold=2, circuit_cooldown_seconds=60.0
    )
    gateway.providers["openai"].always_fail = True
    for _ in range(2):
        resp = client.post("/v1/chat", json=chat_payload(provider="openai"))
        assert resp.json()["provider_used"] == "anthropic"
    assert gateway.breakers["openai"].state == "open"

    # Third request must skip OpenAI entirely instead of trying it.
    resp = client.post("/v1/chat", json=chat_payload(provider="openai"))
    body = resp.json()
    assert body["attempts"][0] == {
        "provider": "openai", "status": "skipped_circuit_open"
    }
    assert body["provider_used"] == "anthropic"
    health = client.get("/health").json()
    assert health["providers"]["openai"]["circuit_breaker"] == "open"


def test_circuit_breaker_recovers_after_cooldown():
    client, gateway = build_client(
        circuit_failure_threshold=1, circuit_cooldown_seconds=0.0
    )
    gateway.providers["openai"].fail_next = 1
    client.post("/v1/chat", json=chat_payload(provider="openai"))
    # Cooldown of 0s => half-open immediately; next success closes it.
    assert gateway.breakers["openai"].state == "half_open"
    resp = client.post("/v1/chat", json=chat_payload(provider="openai"))
    assert resp.json()["provider_used"] == "openai"
    assert gateway.breakers["openai"].state == "closed"
