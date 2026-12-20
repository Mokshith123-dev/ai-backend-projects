"""BM25 keyword search, implemented from scratch (no rank-bm25 needed).

BM25 scores a document for a query by summing, per query term:

    idf(term) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * doc_len / avg_len))

- idf: rare terms count more than common ones.
- tf saturation (k1): the 10th occurrence of a term adds far less than
  the 1st, so keyword stuffing does not win.
- length normalisation (b): long documents are not favoured just for
  containing more words.

This is the classic sparse-retrieval half of hybrid search: it is very
good at exact terms (error codes, policy names, product names) where
dense/vector search can blur distinctions.
"""
from __future__ import annotations

import math
from collections import Counter

from .text import tokenize


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.doc_tokens: list[list[str]] = []
        self.doc_freq: Counter = Counter()
        self.avg_len: float = 0.0

    def build(self, texts: list[str]) -> None:
        self.doc_tokens = [tokenize(t) for t in texts]
        self.doc_freq = Counter()
        for tokens in self.doc_tokens:
            self.doc_freq.update(set(tokens))
        total = sum(len(t) for t in self.doc_tokens)
        self.avg_len = total / len(self.doc_tokens) if self.doc_tokens else 0.0

    def _idf(self, term: str) -> float:
        n_docs = len(self.doc_tokens)
        df = self.doc_freq.get(term, 0)
        # Robertson/Spärck Jones idf with +1 smoothing, floored at 0.
        return max(0.0, math.log(1 + (n_docs - df + 0.5) / (df + 0.5)))

    def scores(self, query: str) -> list[float]:
        """BM25 score for every indexed document (same order as build)."""
        if not self.doc_tokens:
            return []
        query_terms = tokenize(query)
        results: list[float] = []
        for tokens in self.doc_tokens:
            if not tokens:
                results.append(0.0)
                continue
            tf_counts = Counter(tokens)
            length_norm = 1 - self.b + self.b * (len(tokens) / self.avg_len)
            score = 0.0
            for term in query_terms:
                tf = tf_counts.get(term, 0)
                if tf == 0:
                    continue
                score += self._idf(term) * (tf * (self.k1 + 1)) / (
                    tf + self.k1 * length_norm
                )
            results.append(score)
        return results
