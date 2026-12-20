import re

CITATION = re.compile(r"\[[a-z0-9\-]+\.md#\d+\]")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["documents"] == 8
    assert body["chunks"] > body["documents"]


def test_stats(client):
    body = client.get("/stats").json()
    assert "leave-policy.md" in body["sources"]
    assert "tf-idf" in body["dense_backend"]
    assert "bm25" in body["sparse_backend"]
    assert body["tfidf_vocabulary_size"] > 100


def test_ask_returns_grounded_cited_answer(client):
    r = client.post("/ask", json={
        "question": "How many days of paid annual leave do employees get?"})
    assert r.status_code == 200
    body = r.json()
    assert "24 days" in body["answer"]
    assert CITATION.search(body["answer"]), "answer must cite chunk ids"
    assert body["grounded"] is True
    assert "extractive" in body["generation_mode"]
    top = body["citations"][0]
    assert top["source"] == "leave-policy.md"
    assert top["chunk_id"] == "leave-policy.md#0"
    for field in ("score", "dense_score", "bm25_score",
                  "fused_score", "rerank_score", "snippet"):
        assert field in top


def test_ask_unanswerable_question_is_honest(client):
    body = client.post("/ask", json={
        "question": "What is the capital of France?"}).json()
    assert body["grounded"] is False
    assert "could not find" in body["answer"].lower()
    assert body["citations"] == []


def test_ask_top_k_respected(client):
    body = client.post("/ask", json={
        "question": "leave policy days", "top_k": 2}).json()
    assert len(body["citations"]) <= 2


def test_ingest_then_ask(empty_client):
    r = empty_client.post("/ingest", json={"documents": [{
        "source": "handbook.md", "title": "Handbook",
        "text": "# Handbook\n\nThe office gym is open from 6 AM to 9 PM "
                "on weekdays for all employees.",
    }]})
    assert r.status_code == 200
    assert r.json()["ingested"] == 1
    assert r.json()["documents"] == 1

    body = empty_client.post("/ask", json={
        "question": "What time does the office gym open?"}).json()
    assert "6 AM" in body["answer"]
    assert "[handbook.md#0]" in body["answer"]


def test_ingest_replace_clears_previous(client):
    r = client.post("/ingest", json={"replace": True, "documents": [{
        "source": "only.md", "text": "The only document about zebras."}]})
    assert r.json()["documents"] == 1
    assert r.json()["sources"] == ["only.md"]


def test_ingest_validation(empty_client):
    assert empty_client.post("/ingest", json={"documents": []}).status_code == 422
    assert empty_client.post("/ask", json={"question": "x"}).status_code == 422


def test_dashboard_html(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "RAG Pipeline with Hybrid Search" in r.text
    assert "sample data" in r.text.lower()
    assert "leave-policy.md#" in r.text  # sample Q&A with citations
    assert "faithfulness" in r.text.lower()
