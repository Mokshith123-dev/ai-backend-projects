"""FastAPI app: multi-agent workflow API + dashboard.

Run:  uvicorn app.main:app --reload
Docs: http://127.0.0.1:8000/docs   Dashboard: http://127.0.0.1:8000/
"""
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import __version__
from .config import settings
from .dashboard import DASHBOARD_HTML
from .db import WorkflowStore
from .llm import llm_available
from .workflow_engine import WorkflowEngine

app = FastAPI(title="Multi-Agent Workflow System", version=__version__,
              description="Planner/Researcher/Writer/Reviewer agents with tools, "
                          "shared memory, a job queue, and human escalation. "
                          "Learning/demo project; deterministic core, no API keys needed.")
engine = WorkflowEngine()


class WorkflowCreate(BaseModel):
    goal: str = Field(..., min_length=3, examples=["Write a research report on RAG"])
    task_type: str = Field("auto", description="auto | research_report | ticket_triage | data_summary | general")
    context: dict = Field(default_factory=dict)


class ApprovalRequest(BaseModel):
    approved: bool
    reviewer_note: str = ""


def _public(wf: dict) -> dict:
    """Hide raw research payloads from list/detail responses (keep timeline)."""
    research = wf.get("context", {}).get("research", {})
    return {**wf, "context": {k: v for k, v in wf.get("context", {}).items()
                              if k != "research"},
            "tool_calls": research.get("tool_calls", [])}


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    return DASHBOARD_HTML


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__, "database": engine.store.backend,
            "queue_backend": settings.queue_backend, "queue_size": engine.queue.qsize(),
            "llm": llm_available()}


@app.post("/workflows", status_code=201)
def create_workflow(payload: WorkflowCreate):
    wf = engine.submit(goal=payload.goal, task_type=payload.task_type,
                       context=payload.context)
    return _public(wf)


@app.get("/workflows")
def list_workflows(status: str | None = None):
    return [_public(wf) for wf in engine.store.list(status=status)]


@app.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: str):
    wf = engine.store.get(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return _public(wf)


@app.post("/workflows/{workflow_id}/approve")
def approve_workflow(workflow_id: str, payload: ApprovalRequest):
    try:
        wf = engine.approve(workflow_id, approved=payload.approved,
                            reviewer_note=payload.reviewer_note)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return _public(wf)
