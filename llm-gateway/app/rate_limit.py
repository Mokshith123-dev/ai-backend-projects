"""Token-bucket rate limiting, per team (and per API key if supplied).

In-memory is the default and is what the tests exercise. If
``REDIS_URL`` is set, a Redis-backed bucket is used instead so limits
are shared across gateway replicas; if Redis is unreachable or the
``redis`` package is missing, we fall back to in-memory and say so.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass


@dataclass
class RateDecision:
    allowed: bool
    remaining: float
    retry_after_seconds: float = 0.0


class TokenBucketLimiter:
    """Classic token bucket: bursts up to ``capacity``, then refills."""

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}  # key -> (tokens, updated_at)
        self._lock = threading.Lock()

    def allow(self, key: str, capacity: int, refill_per_sec: float) -> RateDecision:
        now = self._clock()
        with self._lock:
            tokens, updated_at = self._buckets.get(key, (float(capacity), now))
            tokens = min(float(capacity), tokens + (now - updated_at) * refill_per_sec)
            if tokens >= 1.0:
                tokens -= 1.0
                self._buckets[key] = (tokens, now)
                return RateDecision(True, remaining=tokens)
            retry_after = (1.0 - tokens) / refill_per_sec if refill_per_sec > 0 else 60.0
            self._buckets[key] = (tokens, now)
            return RateDecision(False, remaining=tokens, retry_after_seconds=retry_after)


class RedisTokenBucketLimiter:
    """Same bucket, stored in Redis via a small Lua script (atomic).

    Optional path: requires ``pip install redis`` and a reachable
    Redis at REDIS_URL. Not exercised by the test-suite (no Redis in
    CI/demo), which is stated honestly in the README.
    """

    _SCRIPT = """
    local key = KEYS[1]
    local capacity = tonumber(ARGV[1])
    local refill = tonumber(ARGV[2])
    local now = tonumber(ARGV[3])
    local data = redis.call('HMGET', key, 'tokens', 'updated_at')
    local tokens = tonumber(data[1]) or capacity
    local updated = tonumber(data[2]) or now
    tokens = math.min(capacity, tokens + (now - updated) * refill)
    local allowed = 0
    if tokens >= 1 then tokens = tokens - 1; allowed = 1 end
    redis.call('HMSET', key, 'tokens', tokens, 'updated_at', now)
    redis.call('EXPIRE', key, 3600)
    return {allowed, tostring(tokens)}
    """

    def __init__(self, redis_url: str) -> None:
        import redis  # optional dependency, imported only on this path

        self._client = redis.Redis.from_url(redis_url, socket_connect_timeout=2)
        self._client.ping()
        self._script = self._client.register_script(self._SCRIPT)

    def allow(self, key: str, capacity: int, refill_per_sec: float) -> RateDecision:
        allowed, tokens = self._script(
            keys=[f"llm-gateway:bucket:{key}"],
            args=[capacity, refill_per_sec, time.time()],
        )
        tokens = float(tokens)
        if int(allowed) == 1:
            return RateDecision(True, remaining=tokens)
        retry_after = (1.0 - tokens) / refill_per_sec if refill_per_sec > 0 else 60.0
        return RateDecision(False, remaining=tokens, retry_after_seconds=retry_after)


def make_limiter(redis_url: str | None):
    """Redis if configured and reachable, otherwise in-memory."""
    if redis_url:
        try:
            return RedisTokenBucketLimiter(redis_url)
        except Exception as exc:  # noqa: BLE001 - demo must still start
            print(f"[llm-gateway] Redis rate limiter unavailable ({exc}); "
                  "falling back to in-memory buckets.")
    return TokenBucketLimiter()
