"""Workflow engine: wires agents + shared memory + queue + escalation."""
from .agents import PlannerAgent, ResearcherAgent, ReviewerAgent, WriterAgent
from .config import settings
from .db import WorkflowStore
from .queue_worker import JobQueue


class WorkflowEngine:
    def __init__(self, store: WorkflowStore | None = None,
                 confidence_threshold: float | None = None):
        self.store = store or WorkflowStore(settings.database_url)
        self.planner = PlannerAgent()
        self.researcher = ResearcherAgent()
        self.writer = WriterAgent()
        self.reviewer = ReviewerAgent(
            settings.confidence_threshold if confidence_threshold is None
            else confidence_threshold)
        self.queue = JobQueue(handler=self._run_workflow,
                              max_retries=settings.max_retries)

    # -- public API -------------------------------------------------------
    def submit(self, goal: str, task_type: str = "auto",
               context: dict | None = None, process_now: bool = True) -> dict:
        wf = self.store.create(goal=goal, task_type=task_type, context=context)
        self.queue.enqueue(wf["id"])
        if process_now:
            # Still goes through the queue/worker (with retries); processed
            # inline so the API response shows the result. Set process_now=False
            # + start_background_worker() for fully async handling.
            self.queue.process_all()
        return self.store.get(wf["id"])

    def approve(self, workflow_id: str, approved: bool,
                reviewer_note: str = "") -> dict | None:
        wf = self.store.get(workflow_id)
        if wf is None:
            return None
        if wf["status"] != "awaiting_human":
            raise ValueError(f"Workflow is '{wf['status']}', not awaiting human approval")
        wf["messages"].append({
            "agent": "Human",
            "content": ("Approved. " if approved else "Rejected. ") + reviewer_note})
        if approved:
            final = wf["context"].get("draft", "")
            if reviewer_note:
                final += f"\n\n_Human reviewer note: {reviewer_note}_"
            return self.store.update(workflow_id, status="completed",
                                     messages=wf["messages"], final_output=final,
                                     escalation_reason=None)
        return self.store.update(workflow_id, status="rejected",
                                 messages=wf["messages"],
                                 escalation_reason=reviewer_note or "Rejected by human reviewer")

    # -- internals --------------------------------------------------------
    def _run_workflow(self, workflow_id: str) -> None:
        wf = self.store.get(workflow_id)
        if wf is None:
            raise KeyError(f"Workflow {workflow_id} not found")
        wf["status"] = "running"
        for agent in (self.planner, self.researcher, self.writer, self.reviewer):
            wf = agent.run(wf)
            for step in wf["steps"]:
                if step["agent"] == agent.name and step["status"] == "pending":
                    step["status"] = "done"
                    break
            self.store.update(workflow_id, status="running", task_type=wf["task_type"],
                              steps=wf["steps"], messages=wf["messages"],
                              context=wf["context"], confidence=wf.get("confidence"))

        review = wf["context"].get("review", {})
        if review.get("escalate"):
            self.store.update(
                workflow_id, status="awaiting_human", steps=wf["steps"],
                messages=wf["messages"], context=wf["context"],
                confidence=wf["confidence"],
                escalation_reason="; ".join(review.get("reasons", [])) or "Low confidence")
        else:
            self.store.update(
                workflow_id, status="completed", steps=wf["steps"],
                messages=wf["messages"], context=wf["context"],
                confidence=wf["confidence"],
                final_output=wf["context"].get("draft", ""))
