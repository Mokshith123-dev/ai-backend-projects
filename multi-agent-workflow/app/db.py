"""Shared memory: workflow state, agent messages, and context.

Default: SQLite (zero setup). Optional: PostgreSQL via
DATABASE_URL=postgresql://user:pass@host/db  (requires `pip install psycopg[binary]`).
Optional vector memory: store knowledge-base embeddings in Chroma and query
them from tools.search_knowledge_base (documented in README; not required).
"""
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkflowStore:
    """Thin persistence layer. One row per workflow; steps/messages as JSON."""

    def __init__(self, database_url: str = "sqlite:///./workflows.db"):
        self.database_url = database_url
        if database_url.startswith(("postgresql://", "postgres://")):
            self.backend = "postgresql"
            try:
                import psycopg  # noqa: F401  (optional dependency)
            except ImportError as exc:
                raise RuntimeError(
                    "DATABASE_URL is PostgreSQL but psycopg is not installed. "
                    "Run: pip install 'psycopg[binary]'  — or unset DATABASE_URL "
                    "to use the default SQLite store."
                ) from exc
            self._conn = psycopg.connect(database_url, autocommit=True)
            self._ph = "%s"
        else:
            self.backend = "sqlite"
            path = database_url.replace("sqlite:///", "").replace("sqlite://", "") or ":memory:"
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._ph = "?"
        self._init_schema()

    def _init_schema(self):
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY, goal TEXT NOT NULL, task_type TEXT NOT NULL,
                status TEXT NOT NULL, confidence REAL, context TEXT NOT NULL,
                steps TEXT NOT NULL, messages TEXT NOT NULL,
                final_output TEXT, escalation_reason TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"""
        )
        if self.backend == "sqlite":
            self._conn.commit()

    # -- CRUD -------------------------------------------------------------
    def create(self, goal: str, task_type: str, context: dict | None = None) -> dict:
        wf = {
            "id": uuid.uuid4().hex[:12], "goal": goal, "task_type": task_type,
            "status": "queued", "confidence": None, "context": context or {},
            "steps": [], "messages": [], "final_output": None,
            "escalation_reason": None, "created_at": _now(), "updated_at": _now(),
        }
        self._conn.execute(
            f"INSERT INTO workflows VALUES ({','.join([self._ph] * 12)})",
            (wf["id"], goal, task_type, wf["status"], None,
             json.dumps(wf["context"]), "[]", "[]", None, None,
             wf["created_at"], wf["updated_at"]),
        )
        if self.backend == "sqlite":
            self._conn.commit()
        return wf

    def get(self, workflow_id: str) -> dict | None:
        cur = self._conn.execute(
            f"SELECT * FROM workflows WHERE id = {self._ph}", (workflow_id,))
        row = cur.fetchone()
        return self._row_to_dict(row, cur) if row else None

    def list(self, status: str | None = None) -> list[dict]:
        if status:
            cur = self._conn.execute(
                f"SELECT * FROM workflows WHERE status = {self._ph} ORDER BY created_at DESC",
                (status,))
        else:
            cur = self._conn.execute("SELECT * FROM workflows ORDER BY created_at DESC")
        return [self._row_to_dict(r, cur) for r in cur.fetchall()]

    def update(self, workflow_id: str, **fields) -> dict | None:
        allowed = {"status", "confidence", "context", "steps", "messages",
                   "final_output", "escalation_reason", "task_type"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get(workflow_id)
        for key in ("context", "steps", "messages"):
            if key in updates:
                updates[key] = json.dumps(updates[key])
        updates["updated_at"] = _now()
        assignments = ", ".join(f"{k} = {self._ph}" for k in updates)
        self._conn.execute(
            f"UPDATE workflows SET {assignments} WHERE id = {self._ph}",
            (*updates.values(), workflow_id))
        if self.backend == "sqlite":
            self._conn.commit()
        return self.get(workflow_id)

    def _row_to_dict(self, row, cur) -> dict:
        if self.backend == "sqlite":
            data = dict(row)
        else:
            cols = [d.name for d in cur.description]
            data = dict(zip(cols, row))
        for key in ("context", "steps", "messages"):
            if isinstance(data.get(key), str):
                data[key] = json.loads(data[key])
        return data
