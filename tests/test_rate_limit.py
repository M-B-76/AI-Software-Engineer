from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_software_engineer.api.rate_limit import RateLimiter, RateLimitMiddleware


def test_rate_limiter_blocks_after_the_configured_number_of_requests() -> None:
    limiter = RateLimiter(rules={}, default=(3, 60))

    allowed = [limiter.allow("client-a", "GET", "/repositories") for _ in range(4)]

    assert allowed == [True, True, True, False]


def test_rate_limiter_tracks_separate_budgets_per_client() -> None:
    limiter = RateLimiter(rules={}, default=(1, 60))

    assert limiter.allow("client-a", "GET", "/repositories") is True
    assert limiter.allow("client-a", "GET", "/repositories") is False
    assert limiter.allow("client-b", "GET", "/repositories") is True


def test_rate_limiter_applies_a_separate_budget_for_matched_rules() -> None:
    limiter = RateLimiter(rules={"/index": (1, 60)}, default=(5, 60))

    assert limiter.allow("client-a", "POST", "/repositories/abc/index") is True
    assert limiter.allow("client-a", "POST", "/repositories/abc/index") is False
    # A different path (and GET requests, which never match a POST-only
    # rule) still draws from the untouched default budget.
    assert limiter.allow("client-a", "GET", "/repositories/abc/index") is True
    assert limiter.allow("client-a", "POST", "/repositories/abc/stats") is True


def test_rate_limiter_reset_clears_all_budgets() -> None:
    limiter = RateLimiter(rules={}, default=(1, 60))
    limiter.allow("client-a", "GET", "/repositories")
    assert limiter.allow("client-a", "GET", "/repositories") is False

    limiter.reset()

    assert limiter.allow("client-a", "GET", "/repositories") is True


def test_rate_limit_middleware_returns_429_once_exceeded() -> None:
    limiter = RateLimiter(rules={}, default=(2, 60))
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, limiter=limiter)

    @app.get("/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)

    assert client.get("/ping").status_code == 200
    assert client.get("/ping").status_code == 200
    third = client.get("/ping")
    assert third.status_code == 429
    assert third.json() == {"detail": "Rate limit exceeded"}
