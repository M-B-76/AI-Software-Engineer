from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from ai_software_engineer.api.chat import create_chat_router
from ai_software_engineer.api.error_handling import handle_unhandled_exception
from ai_software_engineer.api.explorer import create_explorer_router
from ai_software_engineer.api.graph import create_graph_router
from ai_software_engineer.api.maintenance import create_maintenance_router
from ai_software_engineer.api.metrics import create_metrics_router
from ai_software_engineer.api.rate_limit import RateLimiter, RateLimitMiddleware
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.api.repositories import router as repositories_router
from ai_software_engineer.api.retrieval import create_retrieval_router
from ai_software_engineer.logging_config import configure_logging

configure_logging()


class HealthResponse(BaseModel):
    status: str
    service: str


app = FastAPI(
    title="AI Software Engineer API",
    version="0.1.0",
    description="Public API boundary for repository intelligence and AI workflows.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
# Per-client, fixed-window limits. The two expensive POST endpoints (clone
# + parse a repository, run LLM inference) get a tighter budget than
# everything else, which is mostly cheap in-memory reads.
rate_limiter = RateLimiter(
    rules={
        "/index": (20, 60),
        "/ask": (20, 60),
    },
    default=(300, 60),
)
app.add_middleware(RateLimitMiddleware, limiter=rate_limiter)
app.add_exception_handler(Exception, handle_unhandled_exception)
app.include_router(repositories_router)
app.include_router(create_retrieval_router(repository_service))
app.include_router(create_explorer_router(repository_service))
app.include_router(create_chat_router(repository_service))
app.include_router(create_graph_router(repository_service))
app.include_router(create_metrics_router(repository_service))
app.include_router(create_maintenance_router(repository_service))


@app.get("/health", response_model=HealthResponse, tags=["operations"])
def health() -> HealthResponse:
    """Report whether the API boundary is running."""
    return HealthResponse(status="ok", service="api-gateway")
