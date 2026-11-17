"""The FastAPI app. Run with: uv run uvicorn kaabil.main:app --reload (uvicorn not installed yet)."""

from typing import Literal

from fastapi import FastAPI

from kaabil.api.common import ApiError, api_error_handler, roles
from kaabil.api.routers import ALL_ROUTERS
from kaabil.schemas.common import Model

DESCRIPTION = """Kaabil backend. Every error is `{"error": {"code", "message"}}`.

`x-roles` on each operation says who may call it ("public" = no token). Endpoints answer 501 until built.
"""


class HealthOut(Model):
    status: Literal["ok"] = "ok"


def create_app() -> FastAPI:
    app = FastAPI(title="Kaabil API", version="0.1.0", description=DESCRIPTION)
    app.add_exception_handler(ApiError, api_error_handler)
    for router in ALL_ROUTERS:
        app.include_router(router)

    @app.get("/health", response_model=HealthOut, tags=["meta"], openapi_extra=roles("public"))
    def health() -> HealthOut:
        return HealthOut()

    return app


app = create_app()
