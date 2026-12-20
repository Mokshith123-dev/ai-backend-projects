"""Small text helpers shared by chunking, retrieval and evals."""
from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "what", "which", "who", "whom", "when", "where", "why", "how",
    "do", "does", "did", "can", "could", "should", "would", "will",
    "i", "you", "he", "she", "it", "we", "they", "me", "my", "our",
    "your", "his", "her", "its", "their", "this", "that", "these",
    "those", "in", "on", "at", "to", "for", "of", "with", "by", "from",
    "and", "or", "but", "if", "then", "so", "as", "into", "about",
    "many", "much", "any", "all", "each", "per", "via",
}


def _stem(token: str) -> str:
    """Very light stemming so 'employees'/'employee', 'gets'/'get' match."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("es") and not token.endswith("ss"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str, *, drop_stopwords: bool = True) -> list[str]:
    """Lowercase alphanumeric tokens, optionally without stopwords."""
    tokens = _TOKEN_RE.findall(text.lower())
    if drop_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS]
    return [_stem(t) for t in tokens]


def content_tokens(text: str) -> set[str]:
    return set(tokenize(text))


def split_sentences(text: str) -> list[str]:
    """Naive sentence split good enough for extractive answers."""
    # Drop markdown heading lines (and heading fragments left by a chunk
    # boundary, e.g. a lone "Leave" line) so they don't glue onto sentences.
    lines = []
    for ln in text.splitlines():
        stripped = ln.strip()
        if stripped.startswith("#"):
            continue
        if (len(stripped.split()) <= 4 and stripped
                and not stripped.endswith((".", "!", "?", ",", ";", ":"))):
            continue
        lines.append(ln)
    cleaned = re.sub(r"\s+", " ", " ".join(lines).replace("#", " ")).strip()
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if len(p.strip()) > 15]
