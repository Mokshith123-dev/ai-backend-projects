"""Self-contained dashboard HTML (no external CSS/JS/fonts).

Rendered server-side with live sample Q&A (real retrieval scores and
citations from the bundled sample docs), plus a small form that calls
POST /ask from the browser. Sample data is labelled as sample data.
"""
from __future__ import annotations

import html


def render_dashboard(stats: dict, samples: list[dict], evals: dict) -> str:
    sample_cards = []
    for s in samples:
        cites = "".join(
            f"<li><code>{html.escape(c['chunk_id'])}</code> "
            f"score {c['score']:.3f} "
            f"(dense {c['dense_score']:.3f} · bm25 {c['bm25_score']:.3f} · "
            f"rerank {c['rerank_score']:.3f})<br>"
            f"<span class='snippet'>{html.escape(c['snippet'][:180])}…</span></li>"
            for c in s["citations"][:3]
        )
        sample_cards.append(
            f"<div class='card'><h3>{html.escape(s['question'])}</h3>"
            f"<p class='answer'>{html.escape(s['answer'])}</p>"
            f"<p class='label'>Cited sources</p><ul>{cites}</ul></div>"
        )

    avg = evals.get("averages", {})
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RAG Pipeline with Hybrid Search — Dashboard</title>
<style>
 body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;
  background:#0f172a;color:#e2e8f0}}
 header{{padding:28px 24px 8px;max-width:980px;margin:auto}}
 h1{{margin:0 0 6px;font-size:28px}} .sub{{color:#94a3b8;margin:0}}
 main{{max-width:980px;margin:auto;padding:16px 24px 40px}}
 .stats{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
 .stat{{background:#1e293b;border:1px solid #334155;border-radius:10px;
  padding:12px 16px;min-width:130px}}
 .stat b{{display:block;font-size:22px;color:#38bdf8}}
 .stat span{{color:#94a3b8;font-size:12px;text-transform:uppercase;letter-spacing:.05em}}
 .card{{background:#1e293b;border:1px solid #334155;border-radius:12px;
  padding:16px 18px;margin:14px 0}}
 .card h3{{margin:0 0 8px;font-size:16px;color:#f1f5f9}}
 .answer{{line-height:1.55}} .label{{color:#94a3b8;font-size:12px;
  text-transform:uppercase;letter-spacing:.05em;margin:12px 0 4px}}
 ul{{margin:4px 0;padding-left:18px;line-height:1.5}}
 code{{color:#38bdf8}} .snippet{{color:#94a3b8;font-size:13px}}
 .badge{{display:inline-block;background:#164e63;color:#a5f3fc;border-radius:999px;
  padding:2px 10px;font-size:12px;margin-right:6px}}
 form{{display:flex;gap:8px;margin:14px 0}}
 input[type=text]{{flex:1;padding:11px 12px;border-radius:8px;border:1px solid #334155;
  background:#0b1220;color:#e2e8f0;font-size:15px}}
 button{{padding:11px 18px;border:0;border-radius:8px;background:#0284c7;
  color:white;font-size:15px;cursor:pointer}}
 #result{{white-space:pre-wrap;line-height:1.55}}
 footer{{color:#64748b;font-size:13px;max-width:980px;margin:auto;padding:0 24px 28px}}
</style></head><body>
<header>
 <h1>RAG Pipeline with Hybrid Search</h1>
 <p class="sub">Grounded answers over company internal docs, with cited sources.
  Dense TF-IDF + hand-written BM25 + score-fusion reranking — runs locally,
  no paid API keys. <span class="badge">sample data</span>
  <span class="badge">learning project</span></p>
</header>
<main>
 <div class="stats">
  <div class="stat"><b>{stats['documents']}</b><span>documents</span></div>
  <div class="stat"><b>{stats['chunks']}</b><span>chunks</span></div>
  <div class="stat"><b>{stats['tfidf_vocabulary_size']}</b><span>tf-idf terms</span></div>
  <div class="stat"><b>{avg.get('faithfulness', 0):.2f}</b><span>faithfulness</span></div>
  <div class="stat"><b>{avg.get('context_precision', 0):.2f}</b><span>context precision</span></div>
  <div class="stat"><b>{avg.get('answer_relevance', 0):.2f}</b><span>answer relevance</span></div>
 </div>

 <div class="card">
  <h3>Ask the sample company docs</h3>
  <form id="ask-form">
   <input type="text" id="q" placeholder="e.g. How many days of annual leave do employees get?">
   <button type="submit">Ask</button>
  </form>
  <div id="result">Answers are extractive and cited by chunk id, e.g. [leave-policy.md#0].</div>
 </div>

 <h2>Sample Q&amp;A (live retrieval, sample data)</h2>
 {''.join(sample_cards)}
</main>
<footer>Demo/learning project by Venumadhavi Jarugulla — invented sample company
(“Acme Cloud”), in-memory index, extractive answers by default. Optional LLM
generation is env-configured and never required. API: POST /ingest · POST /ask ·
GET /health · GET /stats · GET /evals · docs at /docs</footer>
<script>
document.getElementById('ask-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const q = document.getElementById('q').value.trim();
  const box = document.getElementById('result');
  if (!q) return;
  box.textContent = 'Searching…';
  try {{
    const r = await fetch('/ask', {{method:'POST',
      headers:{{'Content-Type':'application/json'}},
      body: JSON.stringify({{question: q, top_k: 5}})}});
    const d = await r.json();
    const cites = d.citations.map(c =>
      '• ' + c.chunk_id + '  score ' + c.score +
      ' (dense ' + c.dense_score + ', bm25 ' + c.bm25_score + ')').join('\\n');
    box.textContent = d.answer + '\\n\\nCited sources:\\n' + cites +
      '\\n\\nMode: ' + d.generation_mode;
  }} catch (err) {{ box.textContent = 'Request failed: ' + err; }}
}});
</script>
</body></html>"""
