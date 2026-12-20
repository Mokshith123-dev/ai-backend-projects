from app.agents import (PlannerAgent, ResearcherAgent, ReviewerAgent,
                        WriterAgent, detect_task_type)
from app.tools import calculator, data_lookup, extract_expression, search_knowledge_base


def _wf(goal, task_type="auto"):
    return {"goal": goal, "task_type": task_type, "steps": [], "messages": [], "context": {}}


def test_detect_task_types():
    assert detect_task_type("Triage this support ticket bug") == "ticket_triage"
    assert detect_task_type("Summarise sales revenue data") == "data_summary"
    assert detect_task_type("Write a research report on RAG") == "research_report"
    assert detect_task_type("Plan a birthday party") == "general"


def test_planner_creates_steps():
    wf = PlannerAgent().run(_wf("Write a research report on multi-agent systems"))
    assert wf["task_type"] == "research_report"
    assert len(wf["steps"]) == 3
    assert wf["steps"][0]["agent"] == "Researcher"
    assert "Planner" in wf["messages"][0]["agent"]


def test_search_knowledge_base_finds_relevant_docs():
    hits = search_knowledge_base("multi-agent workflow orchestration")
    assert hits and hits[0]["id"] == "kb-003"


def test_search_knowledge_base_no_match():
    assert search_knowledge_base("zzzqqq nonexistenttopic") == []


def test_calculator_basic_and_safe():
    assert calculator("120000+145000+138000+172000") == 575000
    assert calculator("(10 + 5) * 2") == 30
    try:
        calculator("__import__('os').system('ls')")
        assert False, "unsafe expression should be rejected"
    except ValueError:
        pass


def test_extract_expression():
    assert extract_expression("total revenue 120000+145000 please") == "120000+145000"
    assert extract_expression("no maths here") is None


def test_data_lookup_sales_summary():
    result = data_lookup("sales")
    assert result["found"] is True
    assert result["summary"]["total_revenue"] == 575000
    assert result["summary"]["best_quarter"] == "Q4"
    assert data_lookup("unknown")["found"] is False


def test_researcher_calls_tools():
    wf = PlannerAgent().run(_wf(
        "Summarise the sample sales revenue data and calculate 120000+145000"))
    wf = ResearcherAgent().run(wf)
    tool_names = [c["tool"] for c in wf["context"]["research"]["tool_calls"]]
    assert "search_knowledge_base" in tool_names
    assert "calculator" in tool_names
    assert "data_lookup" in tool_names
    assert wf["context"]["research"]["calculation"]["result"] == 265000


def test_writer_drafts_with_sources_and_priority():
    wf = PlannerAgent().run(_wf(
        "Triage this support ticket: production API is down, customers cannot log in"))
    wf = ResearcherAgent().run(wf)
    wf = WriterAgent().run(wf)
    assert wf["context"]["priority"] == "P1"
    assert "P1" in wf["context"]["draft"]


def test_reviewer_high_confidence_with_sources():
    wf = PlannerAgent().run(_wf("Write a research report on multi-agent workflow systems and RAG"))
    wf = ResearcherAgent().run(wf)
    wf = WriterAgent().run(wf)
    wf = ReviewerAgent().run(wf)
    assert wf["confidence"] >= 0.60
    assert wf["context"]["review"]["escalate"] is False


def test_reviewer_escalates_sensitive_task():
    wf = PlannerAgent().run(_wf("Approve a refund payment and delete the customer account"))
    wf = ResearcherAgent().run(wf)
    wf = WriterAgent().run(wf)
    wf = ReviewerAgent().run(wf)
    assert wf["context"]["review"]["escalate"] is True
    assert any("sensitive" in r for r in wf["context"]["review"]["reasons"])


def test_reviewer_escalates_when_no_sources():
    wf = PlannerAgent().run(_wf("Explain zzzqqq nonexistenttopic blorple"))
    wf = ResearcherAgent().run(wf)
    wf = WriterAgent().run(wf)
    wf = ReviewerAgent().run(wf)
    assert wf["context"]["review"]["escalate"] is True
