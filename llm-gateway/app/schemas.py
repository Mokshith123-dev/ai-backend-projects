"""Request/response schemas for the HTTP API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    team: str = Field(min_length=1, examples=["engineering"])
    # Optional provider preference; the gateway falls back automatically.
    provider: Literal["openai", "anthropic", "ollama"] | None = None
    model: str | None = None
    messages: list[Message] = Field(min_length=1)
