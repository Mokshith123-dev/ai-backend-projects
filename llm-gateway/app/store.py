"""Request / fallback-event logging.

SQLite (stdlib) is the default demo store. Setting ``DATABASE_URL``
to a ``postgresql://`` URL switches to PostgreSQL via the optional
``psycopg`` package; the SQL is kept deliberately portable. Usage and
metrics are computed from the logged rows, so the numbers on the
dashboard always match what actually went through the gateway.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS requests (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        team TEXT NOT NULL,
        provider_requested TEXT,
        provider_used TEXT,
        model TEXT,
        prompt_tokens INTEGER NOT NULL DEFAULT 0,
        completion_tokens INTEGER NOT NULL DEFAULT 0,
        total_tokens INTEGER NOT NULL DEFAULT 0,
        cost_usd REAL NOT NULL DEFAULT 0,
        latency_ms REAL NOT NULL DEFAULT 0,
        fallback_used INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL,
        error TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS fallback_events (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        team TEXT NOT NULL,
        from_provider TEXT NOT NULL,
        to_provider TEXT,
        reason TEXT NOT NULL
    )
    """,
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    """Default store. ``path`` may be a file path or ``:memory:``."""

    def __init__(self, path: str = "data/gateway.db") -> None:
        if path != ":memory:":
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            for statement in _SCHEMA:
                self._conn.execute(statement)
            self._conn.commit()

    # -- writes ---------------------------------------------------------
    def log_request(self, **fields) -> str:
        request_id = fields.pop("id", None) or uuid.uuid4().hex
        row = {
            "id": request_id, "created_at": _now(), "team": "",
            "provider_requested": None, "provider_used": None, "model": None,
            "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
            "cost_usd": 0.0, "latency_ms": 0.0, "fallback_used": 0,
            "status": "success", "error": None,
        }
        row.update(fields)
        row["fallback_used"] = 1 if row["fallback_used"] else 0
        columns = ", ".join(row)
        placeholders = ", ".join("?" for _ in row)
        with self._lock:
            self._conn.execute(
                f"INSERT INTO requests ({columns}) VALUES ({placeholders})",
                list(row.values()),
            )
            self._conn.commit()
        return request_id

    def log_fallback(self, team: str, from_provider: str,
                     to_provider: str | None, reason: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO fallback_events "
                "(id, created_at, team, from_provider, to_provider, reason) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, _now(), team, from_provider, to_provider, reason),
            )
            self._conn.commit()

    # -- reads ----------------------------------------------------------
    def _rows(self, query: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            cursor = self._conn.execute(query, params)
            return [dict(r) for r in cursor.fetchall()]

    def team_usage(self, team: str) -> dict:
        rows = self._rows(
            "SELECT COUNT(*) AS requests, "
            "COALESCE(SUM(total_tokens),0) AS total_tokens, "
            "COALESCE(SUM(cost_usd),0) AS cost_usd, "
            "COALESCE(SUM(fallback_used),0) AS fallbacks "
            "FROM requests WHERE team = ? AND status = 'success'",
            (team,),
        )
        return rows[0]

    def all_requests(self) -> list[dict]:
        return self._rows("SELECT * FROM requests ORDER BY created_at")

    def recent_requests(self, limit: int = 20) -> list[dict]:
        return self._rows(
            "SELECT * FROM requests ORDER BY created_at DESC LIMIT ?", (limit,)
        )

    def fallback_count(self) -> int:
        rows = self._rows("SELECT COUNT(*) AS n FROM fallback_events")
        return int(rows[0]["n"])


class PostgresStore(SQLiteStore):
    """Optional PostgreSQL store (same interface, ``psycopg`` driver).

    Only constructed when DATABASE_URL is a postgresql:// URL. The
    schema/SQL above is portable; placeholders are translated to %s.
    Not exercised by the test-suite (no Postgres in the demo env).
    """

    def __init__(self, dsn: str) -> None:  # noqa: D107 - see class docstring
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "DATABASE_URL points at PostgreSQL but `psycopg` is not "
                "installed. Run `pip install psycopg[binary]` or use the "
                "default SQLite DATABASE_URL."
            ) from exc
        self._conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=True)
        self._lock = threading.Lock()
        with self._lock:
            for statement in _SCHEMA:
                self._conn.execute(statement)

    def _execute(self, query: str, params: tuple = ()):
        return self._conn.execute(query.replace("?", "%s"), params)

    def log_request(self, **fields) -> str:  # type: ignore[override]
        request_id = fields.pop("id", None) or uuid.uuid4().hex
        row = {
            "id": request_id, "created_at": _now(), "team": "",
            "provider_requested": None, "provider_used": None, "model": None,
            "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
            "cost_usd": 0.0, "latency_ms": 0.0, "fallback_used": 0,
            "status": "success", "error": None,
        }
        row.update(fields)
        row["fallback_used"] = 1 if row["fallback_used"] else 0
        columns = ", ".join(row)
        placeholders = ", ".join("%s" for _ in row)
        with self._lock:
            self._conn.execute(
                f"INSERT INTO requests ({columns}) VALUES ({placeholders})",
                list(row.values()),
            )
        return request_id

    def log_fallback(self, team, from_provider, to_provider, reason) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO fallback_events "
                "(id, created_at, team, from_provider, to_provider, reason) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (uuid.uuid4().hex, _now(), team, from_provider, to_provider, reason),
            )

    def _rows(self, query: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            cursor = self._execute(query, params)
            return [dict(r) for r in cursor.fetchall()]


def make_store(database_url: str):
    """Pick a store from DATABASE_URL (SQLite by default)."""
    if database_url.startswith(("postgresql://", "postgres://")):
        return PostgresStore(database_url)
    path = database_url
    for prefix in ("sqlite:///", "sqlite://"):
        if path.startswith(prefix):
            path = path[len(prefix):]
            break
    return SQLiteStore(path or "data/gateway.db")
