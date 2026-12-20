"""Configuration from environment variables (all optional, safe defaults)."""
import os
from dataclasses import dataclass


@dataclass
class Settings:
    # SQLite by default; set DATABASE_URL=postgresql://... for PostgreSQL (needs psycopg).
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./workflows.db")
    # Confidence below this triggers human escalation.
    confidence_threshold: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.60"))
    max_retries: int = int(os.getenv("MAX_RETRIES", "3"))
    # Optional LLM keys — NOT required. Core agents are deterministic.
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    # Optional queue backend label: "memory" (default) | "redis" (docs only, see README)
    queue_backend: str = os.getenv("QUEUE_BACKEND", "memory")
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")


settings = Settings()
