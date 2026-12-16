"""Small Redis-backed cache and rate limiter.

Both degrade gracefully: without REDIS_URL (or if Redis is unreachable) the cache is a
no-op and the rate limiter falls back to an in-process counter, so local development
and tests need nothing extra running.
"""

import json
import logging
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from .config import get_settings

log = logging.getLogger(__name__)

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None

_client = None
_client_failed = False


def _redis():
    global _client, _client_failed
    settings = get_settings()
    if _client is not None or _client_failed or not settings.redis_url or redis is None:
        return _client
    try:
        _client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1)
        _client.ping()
        log.info("Connected to Redis cache")
    except Exception as exc:  # noqa: BLE001
        log.warning("Redis unavailable, caching disabled: %s", exc)
        _client, _client_failed = None, True
    return _client


def redis_status() -> str:
    if not get_settings().redis_url:
        return "disabled"
    return "connected" if _redis() else "unavailable"


def _version(user_id: int) -> str:
    r = _redis()
    return (r.get(f"sw:ver:{user_id}") or "0") if r else "0"


def invalidate_user(user_id: int) -> None:
    """Bump the user's cache version so every cached analytics result becomes stale."""
    r = _redis()
    if r:
        try:
            r.incr(f"sw:ver:{user_id}")
        except Exception as exc:  # noqa: BLE001
            log.warning("Cache invalidation failed: %s", exc)


def cached(user_id: int, key: str, compute: Callable[[], Any]) -> Any:
    r = _redis()
    if not r:
        return compute()
    full_key = f"sw:{user_id}:{_version(user_id)}:{key}"
    try:
        hit = r.get(full_key)
        if hit is not None:
            return json.loads(hit)
    except Exception as exc:  # noqa: BLE001
        log.warning("Cache read failed: %s", exc)
    value = compute()
    try:
        r.setex(full_key, get_settings().cache_ttl_seconds, json.dumps(value, default=str))
    except Exception as exc:  # noqa: BLE001
        log.warning("Cache write failed: %s", exc)
    return value


_local_hits: dict[str, list[float]] = defaultdict(list)


def rate_limited(bucket: str, limit: int, window_seconds: int = 60) -> bool:
    """Return True when `bucket` has exceeded `limit` hits in the current window."""
    r = _redis()
    if r:
        try:
            key = f"sw:rl:{bucket}:{int(time.time() // window_seconds)}"
            count = r.incr(key)
            if count == 1:
                r.expire(key, window_seconds)
            return count > limit
        except Exception as exc:  # noqa: BLE001
            log.warning("Rate limiter failed open: %s", exc)
            return False
    now = time.time()
    hits = [t for t in _local_hits[bucket] if now - t < window_seconds]
    hits.append(now)
    _local_hits[bucket] = hits
    return len(hits) > limit


def reset_local_rate_limits() -> None:
    _local_hits.clear()
