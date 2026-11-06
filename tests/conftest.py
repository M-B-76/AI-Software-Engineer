import atexit
import os
import shutil
import tempfile
from pathlib import Path

import pytest

_TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="ai-software-engineer-tests-"))
os.environ["AI_SOFTWARE_ENGINEER_DATA_DIR"] = str(_TEST_DATA_DIR)
atexit.register(shutil.rmtree, str(_TEST_DATA_DIR), ignore_errors=True)


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    # The app (and its rate limiter) is a module-level singleton reused by
    # every test file's TestClient, and Starlette's TestClient always uses
    # the same fake client host - without resetting, request counts would
    # accumulate across unrelated tests instead of each test getting a
    # fresh budget.
    from ai_software_engineer.api.app import rate_limiter

    rate_limiter.reset()
    yield
