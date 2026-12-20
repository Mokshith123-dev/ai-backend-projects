"""Answer generation: grounded extractive answers by default.

Default mode (no API key): pick the sentences from the retrieved
chunks that best cover the question and stitch them together with a
citation after each sentence. Every claim in the answer therefore
comes verbatim from a cited chunk — that is what "grounded" means
here, and the evals measure it.

Optional mode: if LLM_PROVIDER=openai|anthropic and the matching API
key env var is set, the retrieved chunks are sent to that LLM with a
"answer only from context, cite chunk ids" prompt. This is clearly
labelled in the response (generation_mode) and is NEVER required to
run or test the project. Any LLM error falls back to extractive.
"""
from __future__ import annotations

import json
import os
import urllib.request

from .retrieval import RetrievedChunk
from .text import content_tokens, split_sentences

NOT_FOUND = (
    "I could not find anything relevant in the ingested documents "
    "to answer that question."
)


def extractive_answer(question: str, retrieved: list[RetrievedChunk],
                      max_sentences: int = 3) -> str:
    """Best-covering sentences from retrieved chunks, each cited."""
    if not retrieved:
        return NOT_FOUND
    query_terms = content_tokens(question)
    scored: list[tuple[float, int, str, str]] = []
    for rank, hit in enumerate(retrieved):
        for sentence in split_sentences(hit.chunk.text):
            if not sentence.rstrip().endswith((".", "!", "?")):
                continue  # chunk-boundary fragment, not a full sentence
            terms = content_tokens(sentence)
            if not terms:
                continue
            overlap = len(query_terms & terms)
            if overlap == 0:
                continue
            # Coverage of the question, lightly favouring higher-ranked
            # chunks and penalising very long sentences.
            score = overlap / max(len(query_terms), 1) + 0.05 / (rank + 1)
            score -= 0.001 * max(0, len(sentence.split()) - 35)
            scored.append((score, rank, sentence, hit.chunk.chunk_id))

    if not scored:
        # Retrieval found chunks but no sentence covers the question:
        # quote the top chunk's first sentence rather than inventing.
        top = retrieved[0]
        sentences = split_sentences(top.chunk.text)
        if sentences:
            return f"{sentences[0]} [{top.chunk.chunk_id}]"
        return NOT_FOUND

    scored.sort(key=lambda s: s[0], reverse=True)
    chosen, chosen_terms = [], []
    for _score, _rank, sentence, chunk_id in scored:
        terms = content_tokens(sentence)
        # Overlapping chunks repeat sentences; skip near-duplicates.
        if any(len(terms & prev) / max(len(terms | prev), 1) > 0.65
               for prev in chosen_terms):
            continue
        chosen_terms.append(terms)
        chosen.append(f"{sentence} [{chunk_id}]")
        if len(chosen) >= max_sentences:
            break
    return " ".join(chosen)


def _llm_answer(question: str, retrieved: list[RetrievedChunk]) -> str | None:
    """Optional LLM generation. Returns None if not configured/failed."""
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if provider not in {"openai", "anthropic"}:
        return None
    context = "\n\n".join(
        f"[{r.chunk.chunk_id}] {r.chunk.text}" for r in retrieved
    )
    prompt = (
        "Answer the question using ONLY the context below. Cite the "
        "chunk id in square brackets after each claim, e.g. "
        "[leave-policy.md#0]. If the context does not contain the "
        "answer, say so.\n\n"
        f"Context:\n{context}\n\nQuestion: {question}"
    )
    try:
        if provider == "openai":
            key = os.getenv("OPENAI_API_KEY", "")
            if not key:
                return None
            payload = {
                "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {key}"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
            return data["choices"][0]["message"]["content"].strip()
        else:  # anthropic
            key = os.getenv("ANTHROPIC_API_KEY", "")
            if not key:
                return None
            payload = {
                "model": os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
                "max_tokens": 512,
                "messages": [{"role": "user", "content": prompt}],
            }
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json",
                         "x-api-key": key,
                         "anthropic-version": "2023-06-01"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
            return "".join(
                block.get("text", "") for block in data.get("content", [])
            ).strip() or None
    except Exception:
        return None  # never let the optional path break the answer


def generate_answer(question: str, retrieved: list[RetrievedChunk]) -> tuple[str, str]:
    """Return (answer, generation_mode)."""
    if not retrieved:
        return NOT_FOUND, "extractive"
    llm = _llm_answer(question, retrieved)
    if llm:
        provider = os.getenv("LLM_PROVIDER", "").strip().lower()
        return llm, f"llm:{provider} (optional, env-configured)"
    return extractive_answer(question, retrieved), "extractive (local, no API key)"
