import logging

import pytest
from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app

client = TestClient(app, raise_server_exceptions=False)


def test_an_unhandled_exception_returns_a_clean_500_and_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    @app.get("/__test_unhandled_exception__")
    def boom() -> None:
        raise RuntimeError("deliberate test failure")

    try:
        with caplog.at_level(logging.ERROR, logger="errors"):
            response = client.get("/__test_unhandled_exception__")

        assert response.status_code == 500
        # The client never sees internals like the exception message or a
        # traceback - only a generic detail.
        assert response.json() == {"detail": "Internal server error"}

        record = next(r for r in caplog.records if r.name == "errors")
        assert record.path == "/__test_unhandled_exception__"
        assert record.method == "GET"
        assert record.exc_info is not None
    finally:
        app.router.routes = [
            route for route in app.router.routes if getattr(route, "path", None) != "/__test_unhandled_exception__"
        ]
