"""Budget enforcement, rate limiting and unit-level checks."""

from app.budgets import check_budget
from app.config import TeamConfig
from app.rate_limit import TokenBucketLimiter
from app.tokens import estimate_cost_usd, estimate_messages_tokens, estimate_tokens
from tests.conftest import build_client, chat_payload, small_team


def test_budget_exceeded_rejects_request():
    # Budget so small the estimated prompt alone busts it.
    client, _ = build_client(teams=small_team(monthly_budget_usd=0.0000001))
    resp = client.post("/v1/chat", json=chat_payload(team="tiny"))
    assert resp.status_code == 403
    assert resp.json()["error"] == "budget_exceeded"


def test_token_budget_exceeded_rejects_request():
    client, _ = build_client(teams=small_team(monthly_token_budget=5))
    resp = client.post(
        "/v1/chat",
        json=chat_payload(team="tiny", content="a much longer prompt than five tokens"),
    )
    assert resp.status_code == 403
    assert "token" in resp.json()["detail"]


def test_usage_endpoint_tracks_spend_and_warning(client):
    client.post("/v1/chat", json=chat_payload())
    client.post("/v1/chat", json=chat_payload(provider="anthropic"))
    resp = client.get("/teams/engineering/usage")
    assert resp.status_code == 200
    body = resp.json()
    assert body["requests"] == 2
    assert body["total_tokens"] > 0
    assert body["cost_usd_estimate"] > 0
    assert body["monthly_budget_usd"] == 50.0
    assert body["budget_warning"] is False  # nowhere near 80% yet


def test_usage_unknown_team_404(client):
    assert client.get("/teams/nope/usage").status_code == 404


def test_budget_warning_flag_at_80_percent():
    team = TeamConfig("t", monthly_budget_usd=10.0, monthly_token_budget=1000)
    decision = check_budget(team, used_cost_usd=8.5, used_tokens=10,
                            estimated_prompt_tokens=1,
                            estimated_prompt_cost_usd=0.0)
    assert decision.allowed is True
    assert decision.warning is True
    assert decision.cost_percent_used == 85.0


def test_rate_limit_returns_429_with_retry_after():
    client, _ = build_client(
        teams=small_team(rate_capacity=2, rate_refill_per_sec=0.1)
    )
    assert client.post("/v1/chat", json=chat_payload(team="tiny")).status_code == 200
    assert client.post("/v1/chat", json=chat_payload(team="tiny")).status_code == 200
    resp = client.post("/v1/chat", json=chat_payload(team="tiny"))
    assert resp.status_code == 429
    assert resp.json()["error"] == "rate_limited"
    assert int(resp.headers["Retry-After"]) >= 1


def test_rate_limit_is_per_team():
    teams = small_team("a", rate_capacity=1, rate_refill_per_sec=0.01)
    teams.update(small_team("b", rate_capacity=1, rate_refill_per_sec=0.01))
    client, _ = build_client(teams=teams)
    assert client.post("/v1/chat", json=chat_payload(team="a")).status_code == 200
    assert client.post("/v1/chat", json=chat_payload(team="a")).status_code == 429
    # Team B has its own bucket and is unaffected.
    assert client.post("/v1/chat", json=chat_payload(team="b")).status_code == 200


def test_token_bucket_refills_over_time():
    now = [1000.0]
    limiter = TokenBucketLimiter(clock=lambda: now[0])
    assert limiter.allow("k", capacity=1, refill_per_sec=1.0).allowed
    assert not limiter.allow("k", capacity=1, refill_per_sec=1.0).allowed
    now[0] += 1.0  # one second later the bucket has refilled
    assert limiter.allow("k", capacity=1, refill_per_sec=1.0).allowed


def test_token_and_cost_estimation():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 41) == 11  # ceil(41/4)
    messages = [{"role": "user", "content": "hello world"}]
    assert estimate_messages_tokens(messages) > estimate_tokens("hello world")
    assert estimate_cost_usd("ollama", 10_000, 10_000) == 0.0
    assert estimate_cost_usd("openai", 1000, 1000) > 0
