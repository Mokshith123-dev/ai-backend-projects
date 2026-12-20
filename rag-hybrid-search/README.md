# RAG Pipeline with Hybrid Search

Answers questions over company internal documents with **grounded answers and
cited sources** — every claim in an answer points at the chunk it came from,
e.g. `[leave-policy.md#0]`.

Built by **Venumadhavi Jarugulla** (Python Backend Developer, Hyderabad) as an
AI-backend **learning/demo project**. It runs and tests **fully locally with no
paid API keys**: dense retrieval is TF-IDF (scikit-learn), keyword retrieval is
a hand-written BM25, answers are extractive by default, and evaluation metrics
are computed locally. The bundled company ("Acme Cloud") and its documents are
invented sample data, labelled as such everywhere.

![Architecture](docs/images/architecture.png)

![Dashboard (sample data)](docs/images/dashboard.png)

## How it works

1. **Ingest** — `POST /ingest` accepts text/markdown documents. On startup the
   8 bundled sample docs (leave/remote/expense/security policies, product API
   docs, incident runbook, support SLA, onboarding guide) are loaded.
2. **Chunk** — documents are split into overlapping windows (120 words, 30
   overlap) with metadata: `source`, `title`, `chunk_index`, and a stable
   `chunk_id` like `leave-policy.md#0`. Overlap keeps facts that straddle a
   boundary retrievable.
3. **Hybrid retrieval**
   - *Dense*: TF-IDF vectors (unigrams + bigrams, sublinear TF) ranked by
     cosine similarity — the local stand-in for neural embeddings.
   - *Sparse*: BM25 implemented from scratch (IDF, TF saturation, length
     normalisation) — strong on exact terms like `SEV-1` or `429`.
   - *Fusion*: each score list is normalised to [0, 1] and combined
     (`alpha = 0.5` dense weight). Normalising first matters because raw BM25
     scores are unbounded while cosine is not.
   - *Reranking*: an explainable reranker (query-term coverage, exact-phrase
     match, title match) re-scores candidates. Every score is returned in the
     API response, so ranking is fully inspectable.
4. **Answer** — extractive by default: the best-covering sentences from the
   retrieved chunks, each followed by its citation. If nothing relevant is
   found, the API says so instead of inventing an answer. Optional
   OpenAI/Anthropic generation sits behind env vars (see below), is labelled
   in `generation_mode`, and is never required.
5. **Evals** — `GET /evals` runs a 10-question sample set and reports
   Ragas-style metrics approximated locally (no LLM judge):
   *faithfulness* (answer tokens supported by context),
   *context precision* (retrieved chunks from the expected document), and
   *answer relevance* (question/keyword coverage).

Current sample-set scores (top_k = 3): **faithfulness 1.00,
context precision 0.67, answer relevance 0.99**. Faithfulness is ~1 by
construction for extractive answers; context precision is the honest weak
spot — overlapping chunks from the right document plus one neighbour usually
fill the top 3.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# dashboard:  http://localhost:8000/
# API docs:   http://localhost:8000/docs
```

Or with Docker:

```bash
docker build -t rag-hybrid-search .
docker run -p 8000:8000 rag-hybrid-search
```

## API examples

```bash
curl localhost:8000/health
curl localhost:8000/stats
curl localhost:8000/evals

curl -X POST localhost:8000/ask -H 'Content-Type: application/json' -d '{
  "question": "How many days of paid annual leave do employees get?",
  "top_k": 3
}'
```

```json
{
  "question": "How many days of paid annual leave do employees get?",
  "answer": "Every full-time employee at Acme Cloud gets 24 days of paid annual leave per calendar year. [leave-policy.md#0] ...",
  "grounded": true,
  "generation_mode": "extractive (local, no API key)",
  "citations": [
    {"chunk_id": "leave-policy.md#0", "source": "leave-policy.md",
     "score": 0.8875, "dense_score": 0.4308, "bm25_score": 14.3026,
     "fused_score": 1.0, "rerank_score": 0.625, "snippet": "..."}
  ]
}
```

```bash
curl -X POST localhost:8000/ingest -H 'Content-Type: application/json' -d '{
  "documents": [
    {"source": "handbook.md", "title": "Handbook",
     "text": "# Handbook\n\nThe office gym is open from 6 AM to 9 PM."}
  ],
  "replace": false
}'
```

| Endpoint | Description |
|---|---|
| `GET /` | Dashboard: stats, eval scores, sample Q&A with citations + retrieval scores, ask form |
| `GET /health` | Liveness + document/chunk counts |
| `GET /stats` | Index stats and backend details |
| `POST /ingest` | Add/replace documents, re-chunk and re-index |
| `POST /ask` | Question → grounded answer with cited sources and scores |
| `GET /evals` | Ragas-style local metrics on the sample Q&A set |

## Optional LLM generation

Copy `.env.example` to `.env` and set `LLM_PROVIDER=openai` (or `anthropic`)
plus the matching API key. Retrieved chunks are then sent to the LLM with an
"answer only from context, cite chunk ids" prompt. If the provider/key is
unset or the call fails, the app falls back to extractive answers. Nothing in
the test suite needs a key.

## Scaling notes (documented, not implemented)

The in-memory store is the deliberate demo default. The seams for production
are `app/store.py` and `app/retrieval.py`:

- **pgvector**: store chunk embeddings in Postgres, dense search via
  `<=>` cosine distance, sparse side via Postgres full-text search or a BM25
  extension — one database, transactional ingest.
- **Qdrant**: native hybrid search (dense + sparse vectors with RRF fusion)
  if retrieval becomes its own service.
- **Neural embeddings** (sentence-transformers / hosted) would replace the
  TF-IDF index behind the same `build`/`scores` interface; a cross-encoder
  would replace the feature reranker.
- Ingest would move to a background worker with per-tenant access control
  filtering *before* retrieval, not after.

## Project layout

```
app/
  main.py        FastAPI app and endpoints
  models.py      Pydantic request/response models
  chunking.py    overlapping chunker with metadata
  bm25.py        BM25 from scratch
  dense.py       TF-IDF dense index (scikit-learn)
  retrieval.py   hybrid fusion + reranking
  generation.py  extractive answers (+ optional LLM)
  evals.py       Ragas-style local metrics + sample Q&A
  store.py       in-memory document store
  dashboard.py   self-contained dashboard HTML
  text.py        tokenisation / sentence helpers
sample_docs/     8 invented sample company documents
tests/           pytest suite (chunking, BM25, dense, hybrid, API, evals)
scripts/         Pillow image generation for this README
docs/images/     architecture.png, dashboard.png
```

## Tests

```bash
pytest -q   # 29 tests, no API keys, no network
```

Coverage: chunking (size, overlap, metadata, headings), BM25 ranking and
rare-term behaviour, TF-IDF dense retrieval, hybrid fusion/reranking scores,
citations present in answers, honest "not found" answers, ingest → ask flow,
dashboard rendering, and eval scores above thresholds on the sample set
(including top-hit source correctness for all 10 sample questions).

## Skills demonstrated

- FastAPI + Pydantic API design with typed request/response models
- RAG pipeline end to end: ingestion, chunking strategy, indexing, retrieval,
  grounded generation with citations
- Hybrid search: dense vectors + BM25, score normalisation and fusion,
  reranking — and explaining *why* each piece exists
- Retrieval evaluation: faithfulness / context precision / answer relevance
- Honest local fallbacks so the whole system runs without paid services
- Testing, Docker, and documentation with generated architecture/dashboard
  images

## Honest scope

This is a learning project, not a production system: the company and documents
are invented, the index is in-memory (data resets on restart), TF-IDF is a
stand-in for neural embeddings, the reranker is feature-based rather than a
cross-encoder, answers are extractive unless you configure an LLM, and the
eval metrics are transparent token-math approximations of Ragas, not
LLM-judged scores. Each simplification is labelled in code and above, with the
production replacement named.
