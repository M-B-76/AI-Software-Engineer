import logging

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("errors")


async def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    """Last-resort handler for exceptions no route caught itself.

    Without this, FastAPI's default behavior returns an empty-bodied 500
    with no trace of what happened in the structured log stream at all -
    confirmed by deliberately raising inside a throwaway route. This at
    least gives an operator something to grep or alert on; it is not a
    replacement for a real error-tracking service, which needs credentials
    this project doesn't have.
    """
    logger.error(
        "unhandled exception",
        extra={
            "path": request.url.path,
            "method": request.method,
            "client_ip": request.client.host if request.client else None,
        },
        exc_info=exc,
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
