"""Kaabil API. Run: uvicorn app.main:app --reload  (from server/)"""
from contextlib import asynccontextmanager
from importlib import import_module

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  (registers every table)
from app.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.db import Base, make_engine
from app.providers import build_providers
from app.routers import ROUTER_NAMES


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if settings.auto_create_tables:
            Base.metadata.create_all(engine)
        yield
        engine.dispose()

    api = FastAPI(
        title="Kaabil API",
        version="0.1.0",
        description="Voice-first career, scholarship and earning companion for rural students. "
                    "Contract for the Kaabil app and partner portal (Team Cache Me, author manusingh 090).",
        license_info={"name": "Apache-2.0", "identifier": "Apache-2.0"},
        lifespan=lifespan,
    )
    api.state.settings = settings
    api.state.engine = engine
    api.state.sessionmaker = sessionmaker(engine, expire_on_commit=False)
    api.state.providers = build_providers(settings)

    api.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
    register_error_handlers(api)
    for name in ROUTER_NAMES:
        api.include_router(import_module(f"app.routers.{name}").router)

    @api.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return api


app = create_app()
