"""Document chunking: overlapping word windows with metadata.

Why overlap? A fact that straddles a chunk boundary would otherwise be
split in half and retrieved poorly. Overlapping windows keep boundary
context in at least one chunk. Chunk size/overlap are configurable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Chunk:
    chunk_id: str          # e.g. "leave-policy.md#2"
    source: str            # document source / filename
    title: str
    chunk_index: int
    text: str
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "source": self.source,
            "title": self.title,
            "chunk_index": self.chunk_index,
            "text": self.text,
            "metadata": self.metadata,
        }


def chunk_document(
    source: str,
    text: str,
    title: str = "",
    chunk_size: int = 120,
    overlap: int = 30,
) -> list[Chunk]:
    """Split one document into overlapping chunks.

    chunk_size / overlap are measured in words. Markdown headings are
    kept in the text (they carry useful keywords for retrieval).
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")

    # Word spans in the original text, so chunk text preserves line
    # breaks and markdown headings instead of flattening them.
    spans = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    words = spans
    if not words:
        return []

    step = chunk_size - overlap
    chunks: list[Chunk] = []
    index = 0
    for start in range(0, len(words), step):
        window = words[start:start + chunk_size]
        if not window:
            break
        # Avoid a tiny trailing chunk that is pure overlap of the last one.
        if chunks and len(window) <= overlap:
            break
        chunks.append(
            Chunk(
                chunk_id=f"{source}#{index}",
                source=source,
                title=title or source,
                chunk_index=index,
                text=text[window[0][0]:window[-1][1]],
                metadata={"word_count": len(window), "start_word": start},
            )
        )
        index += 1
        if start + chunk_size >= len(words):
            break
    return chunks
