"""API request/response models (Pydantic)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class DocumentIn(BaseModel):
    source: str = Field(..., min_length=1, examples=["leave-policy.md"])
    title: str | None = None
    text: str = Field(..., min_length=1, description="Plain text or Markdown")


class IngestRequest(BaseModel):
    documents: list[DocumentIn] = Field(..., min_length=1)
    replace: bool = Field(
        default=False,
        description="True clears previously ingested documents first",
    )


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3)
    top_k: int = Field(default=5, ge=1, le=20)


class Citation(BaseModel):
    chunk_id: str
    source: str
    title: str
    chunk_index: int
    score: float
    dense_score: float
    bm25_score: float
    fused_score: float
    rerank_score: float
    snippet: str


class AskResponse(BaseModel):
    question: str
    answer: str
    grounded: bool
    generation_mode: str
    citations: list[Citation]
