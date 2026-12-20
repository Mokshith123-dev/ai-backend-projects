def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["database"] == "sqlite"


def test_dashboard_loads(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Multi-Agent Workflow System" in r.text
    assert "Escalation queue" in r.text


def test_create_and_get_workflow(client):
    r = client.post("/workflows", json={
        "goal": "Write a research report on multi-agent workflow systems and RAG"})
    assert r.status_code == 201
    wf = r.json()
    assert wf["status"] == "completed"
    assert wf["steps"] and wf["messages"]
    assert any(c["tool"] == "search_knowledge_base" for c in wf["tool_calls"])

    r2 = client.get(f"/workflows/{wf['id']}")
    assert r2.status_code == 200
    assert r2.json()["id"] == wf["id"]


def test_list_workflows_and_filter(client):
    client.post("/workflows", json={"goal": "Write a research report on RAG retrieval"})
    client.post("/workflows", json={
        "goal": "Approve a refund payment and delete the customer account"})
    all_wf = client.get("/workflows").json()
    assert len(all_wf) == 2
    escalated = client.get("/workflows", params={"status": "awaiting_human"}).json()
    assert len(escalated) == 1


def test_approve_flow_via_api(client):
    wf = client.post("/workflows", json={
        "goal": "Approve a refund payment and delete the customer account"}).json()
    assert wf["status"] == "awaiting_human"
    r = client.post(f"/workflows/{wf['id']}/approve",
                    json={"approved": True, "reviewer_note": "Verified with finance"})
    assert r.status_code == 200
    assert r.json()["status"] == "completed"
    # approving again conflicts
    r2 = client.post(f"/workflows/{wf['id']}/approve", json={"approved": True})
    assert r2.status_code == 409


def test_get_missing_workflow_404(client):
    assert client.get("/workflows/nope123").status_code == 404
    assert client.post("/workflows/nope123/approve",
                       json={"approved": True}).status_code == 404


def test_data_summary_workflow_via_api(client):
    wf = client.post("/workflows", json={
        "goal": "Summarise the sample sales revenue data by quarter and "
                "calculate total revenue 120000+145000+138000+172000"}).json()
    assert wf["task_type"] == "data_summary"
    assert "575,000" in wf["final_output"]
