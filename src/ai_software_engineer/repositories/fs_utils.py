import os
import stat


def clear_readonly_and_retry(func, path, exc_info) -> None:
    """shutil.rmtree error handler: git marks packed object files read-only,
    which raises PermissionError on Windows when rmtree tries to unlink them."""
    os.chmod(path, stat.S_IWRITE)
    func(path)
