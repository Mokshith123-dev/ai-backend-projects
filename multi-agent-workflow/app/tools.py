"""Tools the Researcher agent can call.

Each tool is a plain, testable Python function. In a LangGraph / LLM setup
these same functions would be exposed as tool definitions to the model.
"""
import ast
import json
import operator
import re
from pathlib import Path

KB_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"

# Small sample dataset for the data-lookup tool (labelled sample data).
SAMPLE_DATASETS = {
    "sales": [
        {"quarter": "Q1", "revenue": 120000},
        {"quarter": "Q2", "revenue": 145000},
        {"quarter": "Q3", "revenue": 138000},
        {"quarter": "Q4", "revenue": 172000},
    ],
    "tickets": [
        {"id": "T-1", "priority": "P1", "status": "open"},
        {"id": "T-2", "priority": "P3", "status": "open"},
        {"id": "T-3", "priority": "P2", "status": "resolved"},
    ],
}


def load_knowledge_base(path: Path = KB_PATH) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def search_knowledge_base(query: str, kb: list[dict] | None = None, top_k: int = 3) -> list[dict]:
    """Keyword-overlap search over the sample knowledge base.

    Optional upgrade (documented, not required): embed documents with a
    sentence-transformer and store vectors in Chroma for semantic search.
    """
    kb = kb if kb is not None else load_knowledge_base()
    words = {w for w in re.findall(r"[a-z0-9-]+", query.lower()) if len(w) > 2}
    scored = []
    for doc in kb:
        haystack = f"{doc['title']} {' '.join(doc.get('tags', []))} {doc['content']}".lower()
        score = sum(1 for w in words if w in haystack)
        if score:
            scored.append({**doc, "score": score})
    return sorted(scored, key=lambda d: d["score"], reverse=True)[:top_k]


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.USub: operator.neg}


def _safe_eval(node):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("Unsupported expression")


def calculator(expression: str) -> float:
    """Safely evaluate a basic arithmetic expression (no eval())."""
    cleaned = expression.replace(",", "").replace("x", "*").strip()
    if not re.fullmatch(r"[0-9+\-*/(). %]+", cleaned):
        raise ValueError(f"Unsafe or invalid expression: {expression!r}")
    return _safe_eval(ast.parse(cleaned, mode="eval"))


def extract_expression(text: str) -> str | None:
    """Find something like '120000+145000' or '15 * 4' inside free text."""
    match = re.search(r"\d[\d,]*\s*(?:[+\-*/x]\s*\d[\d,]*\s*)+", text)
    return match.group(0).strip() if match else None


def data_lookup(dataset: str) -> dict:
    """Look up a named sample dataset and return rows + a simple summary."""
    rows = SAMPLE_DATASETS.get(dataset.lower())
    if rows is None:
        return {"dataset": dataset, "found": False, "rows": [],
                "available": sorted(SAMPLE_DATASETS)}
    summary = {}
    if dataset.lower() == "sales":
        revenues = [r["revenue"] for r in rows]
        summary = {"total_revenue": sum(revenues),
                   "best_quarter": max(rows, key=lambda r: r["revenue"])["quarter"],
                   "average_revenue": sum(revenues) / len(revenues)}
    return {"dataset": dataset.lower(), "found": True, "rows": rows, "summary": summary}
