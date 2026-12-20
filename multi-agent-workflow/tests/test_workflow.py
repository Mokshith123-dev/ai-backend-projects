import pytest

from app.db import WorkflowStore
from app.queue_worker import JobQueue


def test_workflow_completes_end_to_end(engine):
    wf = engine.submit("Write a research report on multi-agent workflow systems and RAG")
    assert wf["status"] == "completed"
    assert wf["final_output"]
    assert [m["agent"] for m in wf["messages"]] == [
        "Planner", "Researcher", "Writer", "Reviewer"]
    assert all(s["status"] == "done" for s in wf["steps"])


def test_memory_persistence_roundtrip(tmp_path):
    db_url = f"sqlite:///{tmp_path}/test.db"
    store = WorkflowStore(db_url)
    wf = store.create("goal one", "general", {"k": "v"})
    store.update(wf["id"], status="completed", confidence=0.9,
                 messages=[{"agent": "Planner", "content": "hi"}])
    reopened = WorkflowStore(db_url)  # simulate restart
    loaded = reopened.get(wf["id"])
    assert loaded["status"] == "completed"
    assert loaded["confidence"] == 0.9
    assert loaded["context"] == {"k": "v"}
    assert loaded["messages"][0]["agent"] == "Planner"
    assert reopened.list(status="completed")[0]["id"] == wf["id"]


def test_escalation_then_approval_completes(engine):
    wf = engine.submit("Approve a refund payment and delete the customer account permanently")
    assert wf["status"] == "awaiting_human"
    assert wf["escalation_reason"]
    approved = engine.approve(wf["id"], approved=True, reviewer_note="Checked manually")
    assert approved["status"] == "completed"
    assert "Checked manually" in approved["final_output"]
    assert approved["messages"][-1]["agent"] == "Human"


def test_escalation_then_rejection(engine):
    wf = engine.submit("Transfer money from the bank account as a payment")
    assert wf["status"] == "awaiting_human"
    rejected = engine.approve(wf["id"], approved=False, reviewer_note="Not allowed")
    assert rejected["status"] == "rejected"


def test_approve_non_escalated_raises(engine):
    wf = engine.submit("Write a research report on RAG retrieval")
    assert wf["status"] == "completed"
    with pytest.raises(ValueError):
        engine.approve(wf["id"], approved=True)


def test_queue_processes_all_jobs():
    done = []
    q = JobQueue(handler=done.append)
    for i in range(5):
        q.enqueue(f"wf-{i}")
    assert q.process_all() == 5
    assert done == [f"wf-{i}" for i in range(5)]
    assert q.qsize() == 0


def test_queue_retries_then_succeeds():
    attempts = {"n": 0}
    def flaky(_id):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise RuntimeError("transient failure")
    q = JobQueue(handler=flaky, max_retries=3)
    q.enqueue("wf-flaky")
    assert q.process_all() == 1
    assert attempts["n"] == 3
    assert q.dead_letter == []


def test_queue_dead_letters_after_max_retries():
    def always_fails(_id):
        raise RuntimeError("boom")
    q = JobQueue(handler=always_fails, max_retries=2)
    q.enqueue("wf-bad")
    q.process_all()
    assert len(q.dead_letter) == 1
    assert q.dead_letter[0]["attempts"] == 2


def test_queued_workflow_waits_until_processed(engine):
    wf = engine.submit("Write a research report on RAG", process_now=False)
    assert wf["status"] == "queued"
    engine.queue.process_all()
    assert engine.store.get(wf["id"])["status"] in ("completed", "awaiting_human")
