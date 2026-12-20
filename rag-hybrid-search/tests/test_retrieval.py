from app.bm25 import BM25Index
from app.chunking import chunk_document
from app.dense import TfidfDenseIndex
from app.retrieval import HybridRetriever, rerank_features

DOCS = [
    "Employees get 24 days of paid annual leave every year.",
    "The API rate limit is 600 requests per minute per API key.",
    "During a SEV-1 incident page the incident commander first.",
    "Lunch is served in the cafeteria from noon to two.",
]


def test_bm25_ranks_exact_keyword_match_first():
    index = BM25Index()
    index.build(DOCS)
    scores = index.scores("API rate limit requests per minute")
    assert scores.index(max(scores)) == 1
    assert scores[1] > scores[0] > 0 or scores[1] > 0


def test_bm25_no_match_scores_zero():
    index = BM25Index()
    index.build(DOCS)
    assert index.scores("quantum chromodynamics") == [0.0] * len(DOCS)


def test_bm25_rare_term_beats_common_term():
    index = BM25Index()
    index.build(["the cat sat", "the dog sat", "the zebra sat"])
    scores = index.scores("zebra")
    assert scores[2] > scores[0] == scores[1] == 0.0


def test_dense_tfidf_ranks_relevant_first():
    index = TfidfDenseIndex()
    index.build(DOCS)
    scores = index.scores("how much annual leave do employees get")
    assert scores.index(max(scores)) == 0
    assert index.vocabulary_size > 0


def test_dense_empty_index():
    assert TfidfDenseIndex().scores("anything") == []


def _retriever() -> HybridRetriever:
    chunks = []
    for i, text in enumerate(DOCS):
        chunks.extend(chunk_document(f"doc{i}.md", text, title=f"Doc {i}"))
    retriever = HybridRetriever(alpha=0.5)
    retriever.build(chunks)
    return retriever


def test_hybrid_fusion_returns_scored_citations():
    hits = _retriever().search("annual leave days", top_k=2)
    assert hits and hits[0].chunk.source == "doc0.md"
    top = hits[0]
    assert top.dense_score > 0 and top.bm25_score > 0
    assert 0 < top.fused_score <= 1
    assert 0 <= top.rerank_score <= 1
    assert top.final_score >= hits[-1].final_score  # sorted desc


def test_hybrid_exact_term_query_finds_runbook():
    hits = _retriever().search("SEV-1 incident commander", top_k=1)
    assert hits[0].chunk.source == "doc2.md"


def test_hybrid_no_match_returns_empty():
    assert _retriever().search("quantum chromodynamics lattice") == []


def test_rerank_rewards_coverage_and_title():
    chunk = chunk_document("leave-policy.md",
                           "Employees get annual leave days.",
                           title="Leave Policy")[0]
    good = rerank_features("annual leave days", chunk)
    bad = rerank_features("cafeteria lunch menu", chunk)
    assert good > bad
    assert 0 <= bad <= good <= 1
