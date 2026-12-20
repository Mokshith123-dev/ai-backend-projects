"""LLM providers: mocks by default, real APIs strictly opt-in.

Mock providers simulate latency and failures so routing, fallbacks,
budgets and rate limits can be demonstrated and tested with no API
keys and no cost. Failure injection knobs (``fail_next``,
``timeout_next``, ``always_fail``, ``failure_rate``) exist for the
demo and the test-suite.

Real OpenAI / Anthropic / Ollama calls live in the ``Real*Provider``
classes and are only constructed when ``USE_REAL_PROVIDERS=true`` and
the matching key / URL is configured (see ``make_providers``).
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass

from .config import Settings
from .tokens import DEFAULT_MODELS, estimate_tokens


class ProviderError(Exception):
    """A provider call failed (HTTP error, injected failure, ...)."""


class ProviderTimeout(ProviderError):
    """A provider call timed out."""


@dataclass
class ProviderResult:
    content: str
    model: str
    completion_tokens: int
    latency_ms: float  # simulated for mocks, measured for real providers


class BaseProvider:
    name = "base"
    mode = "mock"
    base_latency_ms = 300.0

    def __init__(
        self,
        failure_rate: float = 0.0,
        max_sleep_ms: float = 5.0,
        rng: random.Random | None = None,
    ) -> None:
        self.failure_rate = failure_rate
        self.max_sleep_ms = max_sleep_ms
        self.rng = rng or random.Random()
        # Failure-injection knobs (demo / tests).
        self.fail_next = 0
        self.timeout_next = 0
        self.always_fail = False

    @property
    def default_model(self) -> str:
        return DEFAULT_MODELS[self.name]

    def _maybe_inject_failure(self) -> None:
        if self.timeout_next > 0:
            self.timeout_next -= 1
            raise ProviderTimeout(f"{self.name} timed out (injected)")
        if self.always_fail or self.fail_next > 0:
            if self.fail_next > 0:
                self.fail_next -= 1
            raise ProviderError(f"{self.name} unavailable (injected failure)")
        if self.failure_rate > 0 and self.rng.random() < self.failure_rate:
            raise ProviderError(f"{self.name} unavailable (simulated failure rate)")

    def complete(self, messages: list[dict], model: str | None = None) -> ProviderResult:
        raise NotImplementedError


class MockProvider(BaseProvider):
    """Deterministic echo-style mock with simulated latency."""

    mode = "mock"

    def complete(self, messages: list[dict], model: str | None = None) -> ProviderResult:
        self._maybe_inject_failure()
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            messages[-1]["content"] if messages else "",
        )
        content = (
            f"[mock-{self.name}] This is a simulated reply to: "
            f"\"{str(last_user)[:120]}\""
        )
        # Simulated latency grows a little with input size; the real sleep
        # is capped so demos/tests stay fast.
        latency_ms = self.base_latency_ms + estimate_tokens(str(last_user)) * 2.0
        time.sleep(min(latency_ms, self.max_sleep_ms) / 1000.0)
        return ProviderResult(
            content=content,
            model=model or self.default_model,
            completion_tokens=estimate_tokens(content),
            latency_ms=round(latency_ms, 1),
        )


class MockOpenAIProvider(MockProvider):
    name = "openai"
    base_latency_ms = 420.0


class MockAnthropicProvider(MockProvider):
    name = "anthropic"
    base_latency_ms = 520.0


class MockOllamaProvider(MockProvider):
    name = "ollama"
    base_latency_ms = 850.0  # local model: slower, but free


# ---------------------------------------------------------------------------
# Optional real providers. Only used when USE_REAL_PROVIDERS=true.
# They use httpx (already a dependency) and raise ProviderError on any
# HTTP/transport problem so the gateway fallback logic works unchanged.
# ---------------------------------------------------------------------------

class RealOpenAIProvider(BaseProvider):
    name = "openai"
    mode = "real"

    def __init__(self, api_key: str, timeout: float = 10.0) -> None:
        super().__init__()
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, messages: list[dict], model: str | None = None) -> ProviderResult:
        import httpx  # local import: mock mode never needs it at call time

        started = time.perf_counter()
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": model or self.default_model, "messages": messages},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # noqa: BLE001 - normalised for fallback logic
            raise ProviderError(f"openai request failed: {exc}") from exc
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        return ProviderResult(
            content=content,
            model=data.get("model", model or self.default_model),
            completion_tokens=usage.get("completion_tokens", estimate_tokens(content)),
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
        )


class RealAnthropicProvider(BaseProvider):
    name = "anthropic"
    mode = "real"

    def __init__(self, api_key: str, timeout: float = 10.0) -> None:
        super().__init__()
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, messages: list[dict], model: str | None = None) -> ProviderResult:
        import httpx

        started = time.perf_counter()
        system = " ".join(m["content"] for m in messages if m.get("role") == "system")
        chat = [m for m in messages if m.get("role") != "system"]
        try:
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                },
                json={
                    "model": model or self.default_model,
                    "max_tokens": 1024,
                    "system": system or None,
                    "messages": chat,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"anthropic request failed: {exc}") from exc
        content = "".join(
            block.get("text", "") for block in data.get("content", [])
            if block.get("type") == "text"
        )
        usage = data.get("usage") or {}
        return ProviderResult(
            content=content,
            model=data.get("model", model or self.default_model),
            completion_tokens=usage.get("output_tokens", estimate_tokens(content)),
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
        )


class RealOllamaProvider(BaseProvider):
    name = "ollama"
    mode = "real"

    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def complete(self, messages: list[dict], model: str | None = None) -> ProviderResult:
        import httpx

        started = time.perf_counter()
        try:
            resp = httpx.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": model or self.default_model,
                    "messages": messages,
                    "stream": False,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"ollama request failed: {exc}") from exc
        content = data.get("message", {}).get("content", "")
        return ProviderResult(
            content=content,
            model=data.get("model", model or self.default_model),
            completion_tokens=data.get("eval_count", estimate_tokens(content)),
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
        )


MOCK_CLASSES = {
    "openai": MockOpenAIProvider,
    "anthropic": MockAnthropicProvider,
    "ollama": MockOllamaProvider,
}

# Default fallback order after the caller's preferred provider.
FALLBACK_ORDER = ["openai", "anthropic", "ollama"]


def make_providers(settings: Settings) -> dict[str, BaseProvider]:
    """Build the provider set. Mock unless real mode is explicitly on."""
    providers: dict[str, BaseProvider] = {}
    for name, cls in MOCK_CLASSES.items():
        providers[name] = cls(
            failure_rate=settings.mock_failure_rates.get(name, 0.0),
            max_sleep_ms=settings.mock_max_sleep_ms,
        )
    if settings.use_real_providers:
        if settings.openai_api_key:
            providers["openai"] = RealOpenAIProvider(
                settings.openai_api_key, settings.provider_timeout_seconds
            )
        if settings.anthropic_api_key:
            providers["anthropic"] = RealAnthropicProvider(
                settings.anthropic_api_key, settings.provider_timeout_seconds
            )
        # Ollama needs no key, just a reachable local server.
        providers["ollama"] = RealOllamaProvider(
            settings.ollama_base_url, max(settings.provider_timeout_seconds, 30.0)
        )
    return providers
