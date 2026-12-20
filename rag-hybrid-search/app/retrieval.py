"""Hybrid retrieval: dense (TF-IDF) + sparse (BM25) + reranking.

Pipeline for one query:
1. Dense scores  — cosine similarity over TF-IDF vectors.
2. BM25 scores   — exact keyword matching.
3. Score fusion  — each score list is normalised to [0, 1] (divided by
   its max) and combined with a weight (alpha for dense). Normalising
   first matters: raw BM25 scores are unbounded while cosine is not,
   so fusing raw scores would let BM25 dominate.
4. Reranking     — a small, explainable reranker over the fused
   candidates: query-term coverage, exact-phrase match and title match.
   In production this slot is a cross-encoder; here the features are
   transparent so every score can be explained in the API response.
"""
from __future__ import annotations

from dataclasses import dataclass

from .bm25 import BM25Index
from .chunking import Chunk
from .dense import TfidfDenseIndex
from .text import content_tokens, tokenize


@dataclass
class RetrievedChunk:
    chunk: Chunk
    dense_score: float
    bm25_score: float
    fused_score: float
    rerank_score: float
    final_score: float

    def to_dict(self, snippet_chars: int = 320) -> dict:
        text = self.chunk.text
        snippet = text if len(text) <= snippet_chars else text[:snippet_chars] + "…"
        return {
            "chunk_id": self.chunk.chunk_id,
            "source": self.chunk.source,
            "title": self.chunk.title,
            "chunk_index": self.chunk.chunk_index,
            "score": round(self.final_score, 4),
            "dense_score": round(self.dense_score, 4),
            "bm25_score": round(self.bm25_score, 4),
            "fused_score": round(self.fused_score, 4),
            "rerank_score": round(self.rerank_score, 4),
            "snippet": snippet,
        }


def _normalise(scores: list[float]) -> list[float]:
    peak = max(scores) if scores else 0.0
    if peak <= 0:
        return [0.0] * len(scores)
    return [s / peak for s in scores]


def rerank_features(query: str, chunk: Chunk) -> float:
    """Explainable rerank score in [0, 1] from three simple features."""
    query_terms = content_tokens(query)
    if not query_terms:
        return 0.0
    chunk_terms = content_tokens(chunk.text)
    coverage = len(query_terms & chunk_terms) / len(query_terms)

    phrase = " ".join(tokenize(query, drop_stopwords=False))
    phrase_hit = 1.0 if phrase and phrase in chunk.text.lower() else 0.0

    title_terms = content_tokens(chunk.title + " " + chunk.source)
    title_hit = len(query_terms & title_terms) / len(query_terms)

    return 0.6 * coverage + 0.25 * phrase_hit + 0.15 * title_hit


class HybridRetriever:
    """In-memory hybrid index over chunks.

    Default store is in-memory (zero setup). For persistence/scale the
    same interface maps to pgvector (dense) + Postgres full-text/BM25,
    or Qdrant hybrid search — documented in the README, not required.
    """

    def __init__(self, alpha: float = 0.5) -> None:
        self.alpha = alpha  # weight for dense; (1 - alpha) for BM25
        self.chunks: list[Chunk] = []
        self.dense = TfidfDenseIndex()
        self.bm25 = BM25Index()

    def build(self, chunks: list[Chunk]) -> None:
        self.chunks = list(chunks)
        texts = [c.text for c in self.chunks]
        self.dense.build(texts)
        self.bm25.build(texts)

    def search(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        if not self.chunks or not query.strip():
            return []
        dense_raw = self.dense.scores(query)
        bm25_raw = self.bm25.scores(query)
        dense_norm = _normalise(dense_raw)
        bm25_norm = _normalise(bm25_raw)

        candidates: list[RetrievedChunk] = []
        for i, chunk in enumerate(self.chunks):
            fused = self.alpha * dense_norm[i] + (1 - self.alpha) * bm25_norm[i]
            if fused <= 0:
                continue
            rerank = rerank_features(query, chunk)
            final = 0.7 * fused + 0.3 * rerank
            candidates.append(
                RetrievedChunk(
                    chunk=chunk,
                    dense_score=dense_raw[i],
                    bm25_score=bm25_raw[i],
                    fused_score=fused,
                    rerank_score=rerank,
                    final_score=final,
                )
            )
        candidates.sort(key=lambda r: r.final_score, reverse=True)
        return candidates[:top_k]
