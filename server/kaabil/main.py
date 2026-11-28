"""The FastAPI app. Run from server/: uv run --env-file .env uvicorn kaabil.main:app --reload"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kaabil.controllers import ALL_ROUTERS
from kaabil.controllers.jobs import webhook_router
from kaabil.core.config import Settings, load_settings
from kaabil.core.http import ApiError, api_error_handler, roles
from kaabil.integrations.tracing import flush_traces
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.repositories.search_indexes import ensure_search_indexes
from kaabil.services.chat_service import chat_runtime
from kaabil.services.embedding_service import embedding_runtime
from kaabil.services.employer_job_service import EmployerJobService, employer_job_runtime
from kaabil.services.mission_service import backfill_photo_bands
from kaabil.services.whatsapp_service import whatsapp_runtime
from kaabil.shared.common import Model

DESCRIPTION = """Kaabil backend. Every error is `{"error": {"code", "message"}}`.

`x-roles` on each operation says who may call it ("public" = no token). Endpoints answer 501 until built.
"""


LOCAL_ORIGIN = r"http://(localhost|127\.0\.0\.1)(:\d+)?"


class HealthOut(Model):
    status: Literal["ok"] = "ok"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.check()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client = connect(settings.mongo_url)
        app.state.db = client[settings.mongo_db]
        try:
            await ensure_indexes(app.state.db)
            await ensure_search_indexes(app.state.db)
            await backfill_photo_bands(app.state.db)
            async with (
                embedding_runtime(settings.embeddings) as embedder,
                chat_runtime(app.state.db, settings, embedder) as chat,
                whatsapp_runtime(app.state.db, settings) as whatsapp,
            ):
                app.state.embedder = embedder
                app.state.chat = chat
                app.state.voice = chat.voice if chat is not None else None
                app.state.vision = chat.vision if chat is not None else None
                app.state.agent_api = chat.api if chat is not None else None
                app.state.whatsapp = whatsapp
                jobs = EmployerJobService(app.state.db, settings, app.state.voice, app.state.agent_api)
                app.state.employer_jobs = jobs
                async with employer_job_runtime(jobs):
                    yield
        finally:
            await client.close()
            await asyncio.to_thread(flush_traces)

    app = FastAPI(title="Kaabil API", version="0.1.0", description=DESCRIPTION, lifespan=lifespan)
    app.state.settings = settings
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_origin_regex=None if settings.env == "prod" else LOCAL_ORIGIN,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    for router in ALL_ROUTERS:
        app.include_router(router)

    @app.get("/health", response_model=HealthOut, tags=["meta"], openapi_extra=roles("public"))
    def health() -> HealthOut:
        return HealthOut()

    return app


app = create_app()


def create_webhook_app(settings: Settings | None = None) -> FastAPI:
    """Tunnel only this listener for a local sandbox demo. The main API consumes its queued jobs."""
    settings = settings or load_settings()
    settings.check()

    @asynccontextmanager
    async def lifespan(listener: FastAPI) -> AsyncIterator[None]:
        client = connect(settings.mongo_url)
        try:
            db = client[settings.mongo_db]
            await ensure_indexes(db)
            listener.state.employer_jobs = EmployerJobService(db, settings, None, None)
            yield
        finally:
            await client.close()

    listener = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    listener.add_exception_handler(ApiError, api_error_handler)
    listener.include_router(webhook_router)
    return listener
