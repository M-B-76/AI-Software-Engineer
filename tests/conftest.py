import atexit
import os
import shutil
import tempfile
from pathlib import Path

_TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="ai-software-engineer-tests-"))
os.environ["AI_SOFTWARE_ENGINEER_DATA_DIR"] = str(_TEST_DATA_DIR)
atexit.register(shutil.rmtree, str(_TEST_DATA_DIR), ignore_errors=True)
