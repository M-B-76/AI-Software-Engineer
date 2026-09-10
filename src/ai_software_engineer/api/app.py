from fastapi import FastAPI
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str


app = FastAPI(
    title="AI Software Engineer API",
    version="0.1.0",
    description="Public API boundary for repository intelligence and AI workflows.",
)


@app.get("/health", response_model=HealthResponse, tags=["operations"])
def health() -> HealthResponse:
    """Report whether the API boundary is running."""
    return HealthResponse(status="ok", service="api-gateway")
