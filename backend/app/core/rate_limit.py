from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import Request

from app.core.config import settings
from app.core.exceptions import AppError


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._windows: dict[str, int] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        if not settings.RATE_LIMIT_ENABLED or limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            stale_keys = [
                k
                for k, bucket in self._buckets.items()
                if not bucket or bucket[-1] <= now - self._windows.get(k, window_seconds)
            ]
            for k in stale_keys:
                self._buckets.pop(k, None)
                self._windows.pop(k, None)

            self._windows[key] = window_seconds
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                if not q:
                    self._buckets.pop(key, None)
                    self._windows.pop(key, None)
                oldest = q[0]
                retry_after = max(1, int(window_seconds - (now - oldest)) + 1)
                raise AppError(
                    code="RATE_LIMITED",
                    message=f"Rate limit exceeded ({limit} requests per {window_seconds}s). Please retry later.",
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._windows.clear()


rate_limiter = SlidingWindowRateLimiter()


def _client_identifier(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit_auth() -> Callable[[Request], None]:
    def _dep(request: Request) -> None:
        key = f"auth:{_client_identifier(request)}:{request.url.path}"
        rate_limiter.check(key, limit=settings.RATE_LIMIT_AUTH_PER_MIN, window_seconds=60)

    return _dep


def rate_limit_heavy() -> Callable[[Request], None]:
    def _dep(request: Request) -> None:
        key = f"heavy:{_client_identifier(request)}:{request.url.path}"
        rate_limiter.check(key, limit=settings.RATE_LIMIT_HEAVY_PER_MIN, window_seconds=60)

    return _dep
