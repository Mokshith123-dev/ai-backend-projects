"""Configuration for the LLM Gateway demo.

Everything has a safe local default: mock providers, in-memory rate
limiting and a SQLite database. Real providers, Redis and PostgreSQL are
opt-in through environment variables and are never required to run or
test this project.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class TeamConfig:
    """Per-team guardrails: monthly budget + rate-limit bucket."""

    name: str
    monthly_budget_usd: float = 25.0
    monthly_token_budget: int = 1_000_000
    rate_capacity: int = 20          # burst size (requests)
    rate_refill_per_sec: float = 1.0  # sustained requests / second


def default_teams() -> dict[str, TeamConfig]:
    return {
        "engineering": TeamConfig("engineering", 50.0, 2_000_000, 30, 2.0),
        "product": TeamConfig("product", 25.0, 1_000_000, 20, 1.0),
        "support": TeamConfig("support", 10.0, 500_000, 15, 1.0),
    }


def _load_dotenv(path: str = ".env") -> None:
    """Tiny .env loader (KEY=VALUE lines) so no extra dependency is needed.

    Real environment variables always win over values in the file.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip().strip("'\""))
    except FileNotFoundError:
        pass


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass
class Settings:
    # Storage: sqlite:///data/gateway.db (default), sqlite:///:memory:,
    # or postgresql://... (optional, needs the `psycopg` package).
    database_url: str = "sqlite:///data/gateway.db"

    # Real providers are OFF unless explicitly enabled, even if a key is
    # present, so the demo can never spend money by accident.
    use_real_providers: bool = False
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"

    # Rate limiting: in-memory by default, Redis only if REDIS_URL is set.
    redis_url: str | None = None

    # Circuit breaker: open after N consecutive failures, retry after cooldown.
    circuit_failure_threshold: int = 3
    circuit_cooldown_seconds: float = 30.0

    provider_timeout_seconds: float = 10.0

    # Simulated mock failure rates (0.0 = never fail). For demos only.
    mock_failure_rates: dict[str, float] = field(default_factory=dict)
    # Cap on the real sleep used to simulate latency (ms). Keeps tests fast
    # while the *reported* latency still looks realistic.
    mock_max_sleep_ms: float = 5.0

    teams: dict[str, TeamConfig] = field(default_factory=default_teams)

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv()
        return cls(
            database_url=os.getenv("DATABASE_URL", "sqlite:///data/gateway.db"),
            use_real_providers=_env_bool("USE_REAL_PROVIDERS", False),
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            redis_url=os.getenv("REDIS_URL") or None,
            circuit_failure_threshold=int(_env_float("CIRCUIT_FAILURE_THRESHOLD", 3)),
            circuit_cooldown_seconds=_env_float("CIRCUIT_COOLDOWN_SECONDS", 30.0),
            provider_timeout_seconds=_env_float("PROVIDER_TIMEOUT_SECONDS", 10.0),
            mock_failure_rates={
                "openai": _env_float("MOCK_OPENAI_FAILURE_RATE", 0.0),
                "anthropic": _env_float("MOCK_ANTHROPIC_FAILURE_RATE", 0.0),
                "ollama": _env_float("MOCK_OLLAMA_FAILURE_RATE", 0.0),
            },
        )
