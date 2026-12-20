"""The gateway itself: routing, fallbacks, circuit breakers, metrics.

Every chat request flows through ``Gateway.chat``:

1. team lookup          -> 404 for unknown teams
2. token-bucket limit   -> 429 + Retry-After when the bucket is empty
3. budget pre-check     -> 403 when the team is at/over budget
4. provider attempts    -> preferred provider first, then fallbacks;
                           failures/timeouts are logged as fallback
                           events and feed a per-provider circuit breaker
5. usage logging        -> tokens, estimated cost, latency (SQLite/PG)
"""

from __future__ import annotations

import math
import time

from .budgets import check_budget
from .config import Settings
from .providers import FALLBACK_ORDER, BaseProvider, ProviderError
from .tokens import estimate_cost_usd, estimate_messages_tokens


class GatewayError(Exception):
    """An error that maps directly onto an HTTP response."""

    def __init__(self, status_code: int, code: str, message: str,
                 retry_after: float | None = None, attempts: list | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retry_after = retry_after
        self.attempts = attempts or []


class CircuitBreaker:
    """Stop hammering a failing provider for a cooldown period.

    closed -> (threshold consecutive failures) -> open
    open   -> (cooldown elapsed) -> half-open (one trial allowed)
    half-open success -> closed; failure -> open again.
    """

    def __init__(self, threshold: int = 3, cooldown_seconds: float = 30.0,
                 clock=time.monotonic) -> None:
        self.threshold = threshold
        self.cooldown_seconds = cooldown_seconds
        self._clock = clock
        self.consecutive_failures = 0
        self.opened_at: float | None = None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        if self._clock() - self.opened_at >= self.cooldown_seconds:
            return "half_open"
        return "open"

    def allow(self) -> bool:
        return self.state != "open"

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.opened_at = None

    def record_failure(self) -> None:
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.threshold:
            self.opened_at = self._clock()


class Gateway:
    def __init__(self, settings: Settings, providers: dict[str, BaseProvider],
                 store, limiter) -> None:
        self.settings = settings
        self.providers = providers
        self.store = store
        self.limiter = limiter
        self.breakers = {
            name: CircuitBreaker(
                settings.circuit_failure_threshold,
                settings.circuit_cooldown_seconds,
            )
            for name in providers
        }

    # ------------------------------------------------------------------
    def _provider_order(self, preferred: str | None) -> list[str]:
        order = [p for p in FALLBACK_ORDER if p in self.providers]
        if preferred and preferred in self.providers:
            order.remove(preferred)
            order.insert(0, preferred)
        return order

    def chat(self, team_name: str, messages: list[dict],
             provider: str | None = None, model: str | None = None,
             api_key: str | None = None,
             demo_fail: set[str] | None = None) -> dict:
        team = self.settings.teams.get(team_name)
        if team is None:
            raise GatewayError(404, "unknown_team",
                               f"Unknown team '{team_name}'. "
                               f"Known teams: {sorted(self.settings.teams)}")

        # 1) Rate limit (per team, or per team+API-key when a key is sent).
        bucket_key = f"{team_name}:{api_key}" if api_key else team_name
        decision = self.limiter.allow(
            bucket_key, team.rate_capacity, team.rate_refill_per_sec
        )
        if not decision.allowed:
            raise GatewayError(
                429, "rate_limited",
                f"Rate limit exceeded for team '{team_name}'.",
                retry_after=max(1, math.ceil(decision.retry_after_seconds)),
            )

        # 2) Budget pre-check using the estimated prompt size/cost.
        order = self._provider_order(provider)
        prompt_tokens = estimate_messages_tokens(messages)
        est_cost = estimate_cost_usd(order[0], prompt_tokens, 0)
        usage = self.store.team_usage(team_name)
        budget = check_budget(
            team, float(usage["cost_usd"]), int(usage["total_tokens"]),
            prompt_tokens, est_cost,
        )
        if not budget.allowed:
            raise GatewayError(403, "budget_exceeded",
                               f"Team '{team_name}': {budget.reason}.")

        # 3) Try providers in order; fall back on failure/timeout.
        attempts: list[dict] = []
        last_error: str | None = None
        for index, name in enumerate(order):
            breaker = self.breakers[name]
            if not breaker.allow():
                attempts.append({"provider": name, "status": "skipped_circuit_open"})
                last_error = f"{name} circuit breaker open"
                if index + 1 < len(order):
                    self.store.log_fallback(team_name, name, order[index + 1],
                                            "circuit breaker open")
                continue
            try:
                if demo_fail and name in demo_fail:
                    # Demo-only failure injection (X-Demo-Fail header).
                    raise ProviderError(f"{name} unavailable (demo header)")
                result = self.providers[name].complete(messages, model=model)
            except ProviderError as exc:
                breaker.record_failure()
                last_error = str(exc)
                attempts.append({"provider": name, "status": "failed",
                                 "error": str(exc)})
                if index + 1 < len(order):
                    self.store.log_fallback(team_name, name, order[index + 1],
                                            str(exc))
                continue

            breaker.record_success()
            attempts.append({"provider": name, "status": "success"})
            total_tokens = prompt_tokens + result.completion_tokens
            cost = estimate_cost_usd(name, prompt_tokens, result.completion_tokens)
            fallback_used = index > 0 or any(
                a["status"] != "success" for a in attempts[:-1]
            )
            request_id = self.store.log_request(
                team=team_name, provider_requested=provider or order[0],
                provider_used=name, model=result.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=result.completion_tokens,
                total_tokens=total_tokens, cost_usd=cost,
                latency_ms=result.latency_ms, fallback_used=fallback_used,
                status="success",
            )
            new_usage = self.store.team_usage(team_name)
            post = check_budget(team, float(new_usage["cost_usd"]),
                                int(new_usage["total_tokens"]), 0, 0.0)
            return {
                "id": request_id,
                "team": team_name,
                "provider_used": name,
                "provider_mode": self.providers[name].mode,
                "model": result.model,
                "content": result.content,
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": result.completion_tokens,
                    "total_tokens": total_tokens,
                    "cost_usd_estimate": cost,
                },
                "latency_ms": result.latency_ms,
                "fallback_used": fallback_used,
                "attempts": attempts,
                "budget_warning": post.warning,
                "budget_cost_percent_used": post.cost_percent_used,
            }

        # 4) Every provider failed / was circuit-open.
        self.store.log_request(
            team=team_name, provider_requested=provider or order[0],
            provider_used=None, model=model, prompt_tokens=prompt_tokens,
            status="failed", error=last_error,
            fallback_used=len(attempts) > 1,
        )
        raise GatewayError(502, "all_providers_failed",
                           f"All providers failed. Last error: {last_error}",
                           attempts=attempts)

    # ------------------------------------------------------------------
    def team_usage(self, team_name: str) -> dict:
        team = self.settings.teams.get(team_name)
        if team is None:
            raise GatewayError(404, "unknown_team", f"Unknown team '{team_name}'.")
        usage = self.store.team_usage(team_name)
        decision = check_budget(team, float(usage["cost_usd"]),
                                int(usage["total_tokens"]), 0, 0.0)
        return {
            "team": team_name,
            "requests": int(usage["requests"]),
            "total_tokens": int(usage["total_tokens"]),
            "cost_usd_estimate": round(float(usage["cost_usd"]), 6),
            "fallbacks": int(usage["fallbacks"]),
            "monthly_budget_usd": team.monthly_budget_usd,
            "monthly_token_budget": team.monthly_token_budget,
            "budget_cost_percent_used": decision.cost_percent_used,
            "budget_token_percent_used": decision.token_percent_used,
            "budget_warning": decision.warning,
            "rate_limit": {
                "capacity": team.rate_capacity,
                "refill_per_sec": team.rate_refill_per_sec,
            },
        }

    def metrics(self) -> dict:
        rows = self.store.all_requests()
        successes = [r for r in rows if r["status"] == "success"]
        latencies = sorted(float(r["latency_ms"]) for r in successes)

        def percentile(p: float) -> float:
            if not latencies:
                return 0.0
            index = min(len(latencies) - 1, math.ceil(p / 100 * len(latencies)) - 1)
            return round(latencies[max(index, 0)], 1)

        per_team: dict[str, dict] = {}
        per_provider: dict[str, dict] = {}
        for row in successes:
            team_entry = per_team.setdefault(
                row["team"], {"requests": 0, "total_tokens": 0, "cost_usd_estimate": 0.0})
            team_entry["requests"] += 1
            team_entry["total_tokens"] += int(row["total_tokens"])
            team_entry["cost_usd_estimate"] = round(
                team_entry["cost_usd_estimate"] + float(row["cost_usd"]), 6)
            provider_entry = per_provider.setdefault(
                row["provider_used"], {"requests": 0, "cost_usd_estimate": 0.0})
            provider_entry["requests"] += 1
            provider_entry["cost_usd_estimate"] = round(
                provider_entry["cost_usd_estimate"] + float(row["cost_usd"]), 6)

        return {
            "total_requests": len(rows),
            "successful_requests": len(successes),
            "failed_requests": len(rows) - len(successes),
            "fallback_count": self.store.fallback_count(),
            "latency_ms": {
                "avg": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
                "p95": percentile(95),
            },
            "total_tokens": sum(int(r["total_tokens"]) for r in successes),
            "total_cost_usd_estimate": round(
                sum(float(r["cost_usd"]) for r in successes), 6),
            "per_team": per_team,
            "per_provider": per_provider,
            "providers": {
                name: {
                    "mode": provider.mode,
                    "circuit_breaker": self.breakers[name].state,
                    "consecutive_failures": self.breakers[name].consecutive_failures,
                }
                for name, provider in self.providers.items()
            },
        }
