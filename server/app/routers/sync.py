"""Endpoints: GET /content-pack, POST /sync/events"""
from datetime import datetime

from fastapi import APIRouter, Query, Response

from app.core.deps import DbDep, ProvidersDep, UserDep
from app.schemas.core import SyncBatchIn, SyncOut
from app.services import content_pack, sync

router = APIRouter(tags=["sync"])


@router.get("/content-pack", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
def get_content_pack(user: UserDep, db: DbDep, since: datetime | None = Query(None)) -> Response:
    data = content_pack.build(db, since)
    return Response(content=data, media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="kaabil-content-pack.zip"'})


@router.post("/sync/events", response_model=SyncOut)
def sync_events(body: SyncBatchIn, user: UserDep, db: DbDep, providers: ProvidersDep) -> SyncOut:
    result = sync.ingest(db, providers, user, body)
    db.commit()
    return result
