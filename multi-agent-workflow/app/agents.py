"""The four agents: Planner, Researcher, Writer, Reviewer.

Deterministic rule/template logic (no LLM keys needed). Each agent reads and
writes the shared workflow dict, and appends a message so the dashboard can
show an agent timeline. To use an LLM instead, replace a `run()` body with a
model call (see app/llm.py) while keeping the same input/output shape.
"""
import re

from . import tools

SENSITIVE_KEYWORDS = ["refund", "payment", "pay ", "delete", "password",
                      "legal", "medical", "salary", "bank", "transfer money",
                      "terminate", "lawsuit"]


def detect_task_type(goal: str) -> str:
    text = goal.lower()
    if any(w in text for w in ("ticket", "triage", "support", "bug", "outage")):
        return "ticket_triage"
    if any(w in text for w in ("sales", "revenue", "data", "summarise", "summarize", "quarter")):
        return "data_summary"
    if any(w in text for w in ("research", "report", "explain", "what is", "overview")):
        return "research_report"
    return "general"


class PlannerAgent:
    name = "Planner"

    PLANS = {
        "research_report": ["Search the knowledge base for relevant sources",
                            "Draft a structured report from the sources",
                            "Review the draft for quality and confidence"],
        "ticket_triage": ["Search triage guidance in the knowledge base",
                          "Classify priority and draft a customer response",
                          "Review classification and escalation need"],
        "data_summary": ["Look up the requested dataset",
                         "Calculate totals with the calculator tool",
                         "Draft a data summary", "Review numbers and confidence"],
        "general": ["Search the knowledge base for context",
                    "Draft a response", "Review quality and confidence"],
    }

    def run(self, wf: dict) -> dict:
        if wf["task_type"] in ("", "auto"):
            wf["task_type"] = detect_task_type(wf["goal"])
        plan = self.PLANS.get(wf["task_type"], self.PLANS["general"])
        wf["steps"] = [{"step": i + 1, "title": title, "agent": agent, "status": "pending"}
                       for i, (title, agent) in enumerate(
                           zip(plan, ["Researcher", "Writer", "Reviewer", "Reviewer"]))]
        wf["messages"].append({"agent": self.name,
                               "content": f"Plan created ({wf['task_type']}): " + " -> ".join(plan)})
        return wf


class ResearcherAgent:
    name = "Researcher"

    def run(self, wf: dict) -> dict:
        tool_calls = []
        hits = tools.search_knowledge_base(wf["goal"])
        tool_calls.append({"tool": "search_knowledge_base",
                           "input": wf["goal"],
                           "output": [{"id": h["id"], "title": h["title"], "score": h["score"]}
                                      for h in hits]})
        research = {"sources": hits, "tool_calls": tool_calls}

        expr = tools.extract_expression(wf["goal"])
        if expr:
            try:
                result = tools.calculator(expr)
                research["calculation"] = {"expression": expr, "result": result}
                tool_calls.append({"tool": "calculator", "input": expr, "output": result})
            except ValueError as exc:
                tool_calls.append({"tool": "calculator", "input": expr, "output": str(exc)})

        for dataset in ("sales", "tickets"):
            if dataset in wf["goal"].lower():
                lookup = tools.data_lookup(dataset)
                research["dataset"] = lookup
                tool_calls.append({"tool": "data_lookup", "input": dataset,
                                   "output": lookup.get("summary", {})})
                break

        wf["context"]["research"] = research
        wf["messages"].append({
            "agent": self.name,
            "content": f"Called {len(tool_calls)} tool(s); found {len(hits)} knowledge-base source(s): "
                       + ", ".join(h["title"] for h in hits) or "none"})
        return wf


class WriterAgent:
    name = "Writer"

    def run(self, wf: dict) -> dict:
        research = wf["context"].get("research", {})
        sources = research.get("sources", [])
        lines = [f"# {wf['task_type'].replace('_', ' ').title()}", "",
                 f"**Goal:** {wf['goal']}", ""]

        if wf["task_type"] == "ticket_triage":
            priority = self._classify_priority(wf["goal"])
            wf["context"]["priority"] = priority
            lines += [f"**Priority:** {priority}",
                      "**Suggested response:** Thank you for reporting this. We have "
                      f"classified it as {priority} and our team is investigating. "
                      "We will update you shortly.", ""]
        if "dataset" in research and research["dataset"].get("found"):
            ds = research["dataset"]
            lines += [f"**Dataset:** {ds['dataset']} (sample data)",
                      f"**Summary:** {ds.get('summary', {})}", ""]
        if "calculation" in research:
            calc = research["calculation"]
            lines += [f"**Calculation:** {calc['expression']} = {calc['result']:,.2f}", ""]

        if sources:
            lines.append("## Findings")
            for src in sources:
                lines.append(f"- **{src['title']}** [{src['id']}]: {src['content']}")
        else:
            lines.append("No matching sources were found in the sample knowledge base, "
                         "so this draft is based only on the goal text.")
        lines += ["", "_Draft generated by the Writer agent (deterministic template; sample data)._"]
        draft = "\n".join(lines)
        wf["context"]["draft"] = draft
        wf["messages"].append({"agent": self.name,
                               "content": f"Draft written ({len(draft)} chars) from {len(sources)} source(s)."})
        return wf

    @staticmethod
    def _classify_priority(goal: str) -> str:
        text = goal.lower()
        if any(w in text for w in ("down", "outage", "cannot log in", "urgent", "production")):
            return "P1"
        if any(w in text for w in ("broken", "error", "fail")):
            return "P2"
        if "feature" in text:
            return "P4"
        return "P3"


class ReviewerAgent:
    name = "Reviewer"

    def __init__(self, confidence_threshold: float = 0.60):
        self.threshold = confidence_threshold

    def run(self, wf: dict) -> dict:
        research = wf["context"].get("research", {})
        sources = research.get("sources", [])
        draft = wf["context"].get("draft", "")

        confidence = 0.35
        reasons = []
        if sources:
            confidence += min(0.15 * len(sources), 0.45)
        else:
            reasons.append("no knowledge-base sources matched the goal")
        if len(draft) > 200:
            confidence += 0.10
        if research.get("calculation") or research.get("dataset", {}).get("found"):
            confidence += 0.10

        sensitive = [kw.strip() for kw in SENSITIVE_KEYWORDS
                     if kw in wf["goal"].lower()]
        if sensitive:
            confidence = min(confidence, 0.40)
            reasons.append(f"sensitive action detected ({', '.join(sensitive)}) — "
                           "a human must approve before this proceeds")

        confidence = round(min(confidence, 0.98), 2)
        wf["confidence"] = confidence
        escalate = confidence < self.threshold
        wf["context"]["review"] = {"confidence": confidence, "escalate": escalate,
                                   "reasons": reasons}
        wf["messages"].append({
            "agent": self.name,
            "content": (f"Confidence {confidence:.2f} (threshold {self.threshold:.2f}). "
                        + ("Escalating to a human: " + "; ".join(reasons) if escalate
                           else "Approved automatically."))})
        return wf
