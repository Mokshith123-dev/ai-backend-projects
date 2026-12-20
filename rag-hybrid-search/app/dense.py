"""Dense retrieval with TF-IDF embeddings (scikit-learn), fully local.

In production this slot is usually a neural embedding model
(e.g. sentence-transformers / OpenAI embeddings) stored in pgvector or
Qdrant. TF-IDF vectors are the honest local fallback: they need no API
key, no model download and no GPU, and they demonstrate the same
pipeline shape — embed chunks, embed the query, rank by cosine
similarity. The interface (build / scores) is what a real embedding
backend would implement too; see README for the pgvector/Qdrant notes.
"""
from __future__ import annotations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class TfidfDenseIndex:
    def __init__(self) -> None:
        self.vectorizer: TfidfVectorizer | None = None
        self.matrix = None  # scipy sparse matrix of chunk vectors

    def build(self, texts: list[str]) -> None:
        if not texts:
            self.vectorizer = None
            self.matrix = None
            return
        self.vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),     # unigrams + bigrams ("sick leave")
            sublinear_tf=True,      # log-scaled term frequency
            min_df=1,
        )
        self.matrix = self.vectorizer.fit_transform(texts)

    @property
    def vocabulary_size(self) -> int:
        return len(self.vectorizer.vocabulary_) if self.vectorizer else 0

    def scores(self, query: str) -> list[float]:
        """Cosine similarity of the query to every chunk, in build order."""
        if self.vectorizer is None or self.matrix is None:
            return []
        query_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(query_vec, self.matrix)[0]
        return [float(s) for s in sims]
