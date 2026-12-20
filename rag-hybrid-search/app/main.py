"""FastAPI app: RAG Pipeline with Hybrid Search.

Endpoints
  GET  /        dashboard (self-contained HTML, sample Q&A + scores)
  GET  /health  liveness + index size
  GET  /stats   documents/chunks/backends
  POST /ingest  add documents (text/markdown), chunk + index them
  POST /ask     question -> grounded answer with cited sources + scores
  GET  /evals   Ragas-style local metrics on the sample Q&A set

Run:  uvicorn app.main:app --reload
No paid API keys are needed for any endpoint.
"""
from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from . import __version__
from .dashboard import render_dashboard
from .evals import SAMPLE_QA, answer_relevance, context_precision, faithfulness
from .generation import NOT_FOUND, generate_answer
from .models import AskRequest, AskResponse, IngestRequest
from .store import DocumentStore


def create_app(load_samples: bool = True) -> FastAPI:
    app = FastAPI(
        title="RAG Pipeline with Hybrid Search",
        description=(
            "Grounded, cited answers over company internal docs. "
            "Hybrid retrieval: TF-IDF dense + hand-written BM25 + "
            "score-fusion reranking. Local by default, no API keys."
        ),
        version=__version__,
    )
    store = DocumentStore(
        chunk_size=int(os.getenv("CHUNK_SIZE_WORDS", "120")),
        overlap=int(os.getenv("CHUNK_OVERLAP_WORDS", "30")),
        alpha=float(os.getenv("HYBRID_ALPHA", "0.5")),
    )
    if load_samples:
        store.load_sample_docs()
    app.state.store = store

    def ask(question: str, top_k: int = 5) -> dict:
        retrieved = store.search(question, top_k=top_k)
        answer, mode = generate_answer(question, retrieved)
        return {
            "question": question,
            "answer": answer,
            "grounded": bool(retrieved) and answer != NOT_FOUND,
            "generation_mode": mode,
            "citations": [r.to_dict() for r in retrieved],
            "_retrieved": retrieved,  # internal, stripped before response
        }

    def run_evals(top_k: int = 3) -> dict:
        rows = []
        for item in SAMPLE_QA:
            result = ask(item["question"], top_k=top_k)
            retrieved = result.pop("_retrieved")
            rows.append({
                "question": item["question"],
                "expected_source": item["expected_source"],
                "retrieved_sources": [r.chunk.source for r in retrieved],
                "answer": result["answer"],
                "faithfulness": round(faithfulness(
                    result["answer"], [r.chunk.text for r in retrieved]), 4),
                "context_precision": round(context_precision(
                    [r.chunk.source for r in retrieved],
                    item["expected_source"]), 4),
                "answer_relevance": round(answer_relevance(
                    item["question"], result["answer"],
                    item.get("expected_keywords")), 4),
            })
        averages = {
            metric: round(sum(r[metric] for r in rows) / len(rows), 4)
            for metric in ("faithfulness", "context_precision",
                           "answer_relevance")
        } if rows else {}
        return {
            "note": ("Ragas-style metrics approximated locally with token "
                     "maths — no LLM judge, no API key. See app/evals.py."),
            "sample_size": len(rows),
            "top_k": top_k,
            "averages": averages,
            "results": rows,
        }

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard() -> str:
        samples = []
        for item in SAMPLE_QA[:4]:
            result = ask(item["question"], top_k=3)
            result.pop("_retrieved")
            samples.append(result)
        return render_dashboard(store.stats(), samples, run_evals())

    @app.get("/health")
    def health() -> dict:
        stats = store.stats()
        return {"status": "ok", "version": __version__,
                "documents": stats["documents"], "chunks": stats["chunks"]}

    @app.get("/stats")
    def stats() -> dict:
        return store.stats()

    @app.post("/ingest")
    def ingest(payload: IngestRequest) -> dict:
        docs = [d.model_dump() for d in payload.documents]
        result = store.ingest(docs, replace=payload.replace)
        return {"ingested": len(docs), **result}

    @app.post("/ask", response_model=AskResponse)
    def ask_endpoint(payload: AskRequest) -> dict:
        result = ask(payload.question, top_k=payload.top_k)
        result.pop("_retrieved")
        return result

    @app.get("/evals")
    def evals(top_k: int = 3) -> dict:
        return run_evals(top_k=top_k)

    return app


app = create_app()
