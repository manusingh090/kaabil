from importlib import import_module

from fastapi import FastAPI

from app.routers import ROUTER_NAMES

app = FastAPI(
    title="Kaabil API",
    version="0.1.0",
    description="Voice-first career, scholarship and earning companion for rural students.",
    license_info={"name": "Apache-2.0"},
)

for name in ROUTER_NAMES:
    app.include_router(import_module(f"app.routers.{name}").router)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}
