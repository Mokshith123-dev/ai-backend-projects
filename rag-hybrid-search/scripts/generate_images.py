"""Generate README images with Pillow (no browser needed).

  docs/images/architecture.png  pipeline diagram
  docs/images/dashboard.png     dashboard-style rendering using REAL
                                retrieval output over the sample docs
                                (labelled sample data)

Run:  python scripts/generate_images.py
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "images"
FONT_DIR = "/usr/share/fonts/truetype/dejavu"

BG = (15, 23, 42)
CARD = (30, 41, 59)
BORDER = (51, 65, 85)
TEXT = (226, 232, 240)
MUTED = (148, 163, 184)
ACCENT = (56, 189, 248)
GREEN = (52, 211, 153)
AMBER = (251, 191, 36)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(f"{FONT_DIR}/{name}", size)
    except OSError:
        return ImageFont.load_default()


def box(draw, xy, title, lines, title_color=ACCENT):
    x0, y0, x1, y1 = xy
    draw.rounded_rectangle(xy, radius=14, fill=CARD, outline=BORDER, width=2)
    draw.text((x0 + 18, y0 + 14), title, font=font(21, bold=True), fill=title_color)
    y = y0 + 50
    for line in lines:
        draw.text((x0 + 18, y), line, font=font(17), fill=TEXT)
        y += 26


def arrow(draw, start, end):
    draw.line([start, end], fill=ACCENT, width=3)
    ex, ey = end
    draw.polygon([(ex, ey), (ex - 12, ey - 6), (ex - 12, ey + 6)], fill=ACCENT)


def architecture() -> None:
    img = Image.new("RGB", (1400, 820), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 30), "RAG Pipeline with Hybrid Search — Architecture",
           font=font(32, bold=True), fill=TEXT)
    d.text((40, 78), "Local by default · no paid API keys · learning/demo project",
           font=font(19), fill=MUTED)

    box(d, (40, 140, 330, 300), "1 · INGEST",
        ["POST /ingest", "text / markdown docs", "sample company docs", "(invented, labelled)"])
    box(d, (390, 140, 680, 300), "2 · CHUNK",
        ["overlapping windows", "120 words, 30 overlap", "metadata: source,", "chunk index, chunk id"])
    box(d, (740, 140, 1030, 300), "3 · INDEX (in-memory)",
        ["dense: TF-IDF vectors", "(scikit-learn)", "sparse: BM25", "(hand-written)"])
    box(d, (1090, 140, 1360, 300), "Optional at scale",
        ["pgvector / Qdrant", "neural embeddings", "cross-encoder rerank", "(docs only)"], AMBER)
    arrow(d, (330, 220), (386, 220))
    arrow(d, (680, 220), (736, 220))

    box(d, (40, 400, 330, 560), "4 · ASK",
        ["POST /ask", "question + top_k", "dashboard form", "at GET /"])
    box(d, (390, 400, 680, 560), "5 · HYBRID RETRIEVE",
        ["dense cosine scores", "+ BM25 scores", "normalise + fuse", "(alpha = 0.5)"])
    box(d, (740, 400, 1030, 560), "6 · RERANK",
        ["query-term coverage", "exact-phrase match", "title match", "explainable scores"])
    box(d, (1090, 400, 1360, 560), "7 · ANSWER + CITE",
        ["extractive, grounded", "citation per claim", "[leave-policy.md#0]", "optional LLM via env"], GREEN)
    arrow(d, (330, 480), (386, 480))
    arrow(d, (680, 480), (736, 480))
    arrow(d, (1030, 480), (1086, 480))
    # index feeds retrieval
    d.line([(885, 300), (885, 350), (535, 350), (535, 396)], fill=ACCENT, width=3)
    d.polygon([(535, 400), (529, 388), (541, 388)], fill=ACCENT)

    box(d, (40, 630, 680, 770), "EVALS  ·  GET /evals",
        ["Ragas-style, computed locally (no LLM judge):",
         "faithfulness · context precision · answer relevance"])
    box(d, (740, 630, 1360, 770), "API",
        ["GET /health · GET /stats · POST /ingest · POST /ask",
         "FastAPI + Pydantic · pytest · Docker"], GREEN)

    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / "architecture.png")
    print("wrote", OUT / "architecture.png")


def dashboard() -> None:
    # Real retrieval output over the bundled sample docs.
    from app.evals import SAMPLE_QA, answer_relevance, context_precision, faithfulness
    from app.generation import generate_answer
    from app.store import DocumentStore

    store = DocumentStore()
    store.load_sample_docs()
    stats = store.stats()

    rows, metrics = [], []
    for item in SAMPLE_QA:
        hits = store.search(item["question"], top_k=3)
        answer, _ = generate_answer(item["question"], hits)
        metrics.append((
            faithfulness(answer, [h.chunk.text for h in hits]),
            context_precision([h.chunk.source for h in hits],
                              item["expected_source"]),
            answer_relevance(item["question"], answer,
                             item.get("expected_keywords")),
        ))
        rows.append((item["question"], answer, hits))
    avg = [sum(m[i] for m in metrics) / len(metrics) for i in range(3)]

    img = Image.new("RGB", (1400, 1000), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 30), "RAG Pipeline with Hybrid Search", font=font(34, bold=True), fill=TEXT)
    d.text((40, 80), "Grounded answers with cited sources  ·  sample data (invented company)",
           font=font(19), fill=MUTED)

    cards = [(str(stats["documents"]), "DOCUMENTS"), (str(stats["chunks"]), "CHUNKS"),
             (str(stats["tfidf_vocabulary_size"]), "TF-IDF TERMS"),
             (f"{avg[0]:.2f}", "FAITHFULNESS"), (f"{avg[1]:.2f}", "CONTEXT PRECISION"),
             (f"{avg[2]:.2f}", "ANSWER RELEVANCE")]
    x = 40
    for value, label in cards:
        d.rounded_rectangle((x, 125, x + 205, 215), radius=12, fill=CARD, outline=BORDER, width=2)
        d.text((x + 16, 138), value, font=font(30, bold=True), fill=ACCENT)
        d.text((x + 16, 182), label, font=font(13), fill=MUTED)
        x += 222

    y = 245
    for question, answer, hits in rows[:3]:
        d.rounded_rectangle((40, y, 1360, y + 225), radius=14, fill=CARD, outline=BORDER, width=2)
        d.text((64, y + 16), question, font=font(20, bold=True), fill=TEXT)
        yy = y + 52
        for line in textwrap.wrap(answer, width=128)[:3]:
            d.text((64, yy), line, font=font(17), fill=TEXT)
            yy += 25
        yy += 6
        d.text((64, yy), "CITED SOURCES", font=font(13, bold=True), fill=MUTED)
        yy += 24
        for hit in hits[:2]:
            d.text((64, yy),
                   f"{hit.chunk.chunk_id}   score {hit.final_score:.3f}   "
                   f"(dense {hit.dense_score:.3f} · bm25 {hit.bm25_score:.3f} · "
                   f"rerank {hit.rerank_score:.3f})",
                   font=font(16), fill=ACCENT)
            yy += 24
        y += 245

    d.text((40, 965), "Dashboard at GET / · extractive answers, no API key · sample data",
           font=font(16), fill=MUTED)
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / "dashboard.png")
    print("wrote", OUT / "dashboard.png")


if __name__ == "__main__":
    architecture()
    dashboard()
