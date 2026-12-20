"""Shared fixtures: an app wired to in-memory store + mock providers."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, TeamConfig, default_teams
from app.main import create_app
from app.providers import make_providers
from app.rate_limit import TokenBucketLimiter
from app.store import SQLiteStore


def build_client(teams=None, **settings_overrides):
    """Return (client, gateway) with fast, isolated demo wiring."""
    settings = Settings(
        database_url="sqlite:///:memory:",
        teams=teams or default_teams(),
        mock_max_sleep_ms=0,
        **settings_overrides,
    )
    app = create_app(
        settings=settings,
        providers=make_providers(settings),
        store=SQLiteStore(":memory:"),
        limiter=TokenBucketLimiter(),
    )
    return TestClient(app), app.state.gateway


@pytest.fixture()
def client_and_gateway():
    return build_client()


@pytest.fixture()
def client(client_and_gateway):
    return client_and_gateway[0]


@pytest.fixture()
def gateway(client_and_gateway):
    return client_and_gateway[1]


def chat_payload(team="engineering", provider=None, content="Hello gateway"):
    payload = {"team": team, "messages": [{"role": "user", "content": content}]}
    if provider:
        payload["provider"] = provider
    return payload


def small_team(name="tiny", **kwargs):
    defaults = dict(monthly_budget_usd=25.0, monthly_token_budget=1_000_000,
                    rate_capacity=20, rate_refill_per_sec=1.0)
    defaults.update(kwargs)
    return {name: TeamConfig(name, **defaults)}
