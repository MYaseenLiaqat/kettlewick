"""HTTP layer. Thin on purpose: validation here, everything else in service.py."""
from __future__ import annotations

from typing import Any, Literal

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from .llm import LLMProvider, build_provider
from .loader import load_dataset
from .policy import PolicyBook
from .service import Service
from .settings import Settings
from .store import Store


PAGE = Path(__file__).parent / "static" / "index.html"


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    order_id: str | None = None
    customer_id: str | None = None
    audience: Literal["agent", "customer"] = "agent"  # default: internal, agent-facing

    @field_validator("order_id", "customer_id", mode="before")
    @classmethod
    def _text(cls, v: Any) -> Any:
        return None if v is None else str(v)


class AskResponse(BaseModel):
    answer: str
    evidence: list[dict[str, Any]]
    method: str
    status: Literal["answered", "refused", "needs_clarification"]


def create_app(settings: Settings | None = None, provider: LLMProvider | None = None) -> FastAPI:
    """Loads the data once, at startup. `provider` lets tests inject a mock model."""
    settings = settings or Settings()
    dataset = load_dataset(settings.data_dir)  # raises DataError with a clear message if anything is wrong
    service = Service(Store(dataset), PolicyBook(dataset.policies), settings.today, settings.holiday_set(),
                      provider if provider is not None else build_provider(settings))
    app = FastAPI(title="Kettlewick Support Copilot")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "today": settings.today.isoformat(), "orders": len(service.store.orders),
                "model": service.provider.name}

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:  # manual-check page, same origin as the API
        return FileResponse(PAGE, media_type="text/html")

    @app.post("/ask", response_model=AskResponse)
    def ask(req: AskRequest) -> dict:
        return service.ask(req.question, req.order_id, req.customer_id, req.audience)

    return app
