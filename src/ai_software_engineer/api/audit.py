import logging
from uuid import UUID

from starlette.requests import Request

_audit_logger = logging.getLogger("audit")


def audit_log(
    action: str,
    repository_id: UUID | None,
    request: Request | None = None,
    **extra: object,
) -> None:
    """Emits a structured audit entry for repository access or a destructive
    action. There's no user-auth system yet, so the client IP is the
    closest available identity signal - still useful for after-the-fact
    investigation of who touched what, from where, and when."""
    client_ip = request.client.host if request is not None and request.client else None
    _audit_logger.info(
        action,
        extra={
            "audit": True,
            "action": action,
            "repository_id": str(repository_id) if repository_id is not None else None,
            "client_ip": client_ip,
            **extra,
        },
    )
