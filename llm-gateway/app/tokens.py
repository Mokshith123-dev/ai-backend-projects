"""Token estimation and cost estimation.

A real gateway would use each provider's tokenizer / reported usage.
For this learning project we use the common rough rule of thumb
(~4 characters per token) and a small static price table. All costs
returned by the API are labelled *estimates* for exactly this reason.
"""

from __future__ import annotations

import math

# Default model per provider (mock names mirror the real ones so the
# routing code reads the same way it would in production).
DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
    "ollama": "llama3.1",
}

# Estimated USD per 1,000 tokens: (prompt, completion).
# Ollama runs locally, so its marginal cost is treated as zero.
PRICE_PER_1K_TOKENS: dict[str, tuple[float, float]] = {
    "openai": (0.00015, 0.0006),
    "anthropic": (0.0008, 0.004),
    "ollama": (0.0, 0.0),
}


def estimate_tokens(text: str) -> int:
    """Rough token count: ceil(chars / 4), at least 1 for non-empty text."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def estimate_messages_tokens(messages: list[dict]) -> int:
    """Prompt tokens for a chat message list (+ small per-message overhead)."""
    total = 0
    for message in messages:
        total += estimate_tokens(str(message.get("content", "")))
        total += 4  # role / formatting overhead, as in real chat APIs
    return total


def estimate_cost_usd(provider: str, prompt_tokens: int, completion_tokens: int) -> float:
    prompt_rate, completion_rate = PRICE_PER_1K_TOKENS.get(provider, (0.0, 0.0))
    cost = (prompt_tokens / 1000.0) * prompt_rate
    cost += (completion_tokens / 1000.0) * completion_rate
    return round(cost, 8)
