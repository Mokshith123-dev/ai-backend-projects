"""In-memory document store: ingest -> chunk -> (re)build hybrid index.

Keeping the store in-memory makes the demo zero-setup. The seam for a
real deployment is this class: swap the dict + in-memory indexes for
Postgres/pgvector or Qdrant (see README) without touching the API.
"""
from __future__ import annotations

import threading
from pathlib import Path

from .chunking import Chunk, chunk_document
from .retrieval import HybridRetriever, RetrievedChunk

SAMPLE_DOCS_DIR = Path(__file__).resolve().parent.parent / "sample_docs"


class DocumentStore:
    def __init__(self, chunk_size: int = 120, overlap: int = 30,
                 alpha: float = 0.5) -> None:
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.documents: dict[str, dict] = {}   # source -> {title, text}
        self.chunks: list[Chunk] = []
        self.retriever = HybridRetriever(alpha=alpha)
        self._lock = threading.Lock()

    def ingest(self, documents: list[dict], replace: bool = False) -> dict:
        """Add (or replace) documents and rebuild the index."""
        with self._lock:
            if replace:
                self.documents.clear()
            for doc in documents:
                source = doc["source"].strip()
                self.documents[source] = {
                    "title": (doc.get("title") or source).strip(),
                    "text": doc["text"],
                }
            self._rebuild()
            return self.stats()

    def _rebuild(self) -> None:
        self.chunks = []
        for source, doc in sorted(self.documents.items()):
            self.chunks.extend(
                chunk_document(
                    source=source,
                    text=doc["text"],
                    title=doc["title"],
                    chunk_size=self.chunk_size,
                    overlap=self.overlap,
                )
            )
        self.retriever.build(self.chunks)

    def search(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        return self.retriever.search(query, top_k=top_k)

    def load_sample_docs(self) -> int:
        """Ingest the bundled sample company docs. Returns doc count."""
        docs = []
        for path in sorted(SAMPLE_DOCS_DIR.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            title = text.splitlines()[0].lstrip("# ").strip() if text else path.name
            docs.append({"source": path.name, "title": title, "text": text})
        if docs:
            self.ingest(docs, replace=True)
        return len(docs)

    def stats(self) -> dict:
        return {
            "documents": len(self.documents),
            "chunks": len(self.chunks),
            "sources": sorted(self.documents.keys()),
            "chunk_size_words": self.chunk_size,
            "chunk_overlap_words": self.overlap,
            "dense_backend": "tf-idf (scikit-learn, local)",
            "sparse_backend": "bm25 (hand-written, local)",
            "tfidf_vocabulary_size": self.retriever.dense.vocabulary_size,
            "hybrid_alpha_dense_weight": self.retriever.alpha,
            "store": "in-memory (pgvector/Qdrant optional, see README)",
        }
