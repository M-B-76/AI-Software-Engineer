import time
from collections import defaultdict
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response


class RateLimiter:
    """Fixed-window request limiter, keyed per client and per matching rule
    so one client's heavy use of one endpoint class doesn't starve its
    budget for another."""

    def __init__(
        self,
        rules: dict[str, tuple[int, int]],
        default: tuple[int, int],
    ) -> None:
        # rules: path suffix (matched only against POST requests) -> (max_requests, window_seconds)
        self._rules = rules
        self._default = default
        self._buckets: dict[tuple[str, str], list[float]] = defaultdict(list)
        self._lock = Lock()

    def _rule_key(self, method: str, path: str) -> str:
        if method == "POST":
            for suffix in self._rules:
                if path.endswith(suffix):
                    return suffix
        return "__default__"

    def allow(self, client_key: str, method: str, path: str) -> bool:
        rule_key = self._rule_key(method, path)
        max_requests, window_seconds = self._rules.get(rule_key, self._default)
        now = time.monotonic()
        with self._lock:
            bucket = self._buckets[(client_key, rule_key)]
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.pop(0)
            if len(bucket) >= max_requests:
                return False
            bucket.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, limiter: RateLimiter) -> None:
        super().__init__(app)
        self._limiter = limiter

    async def dispatch(self, request: Request, call_next) -> Response:
        client_key = request.client.host if request.client else "unknown"
        if not self._limiter.allow(client_key, request.method, request.url.path):
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        return await call_next(request)
