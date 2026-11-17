from fastapi import APIRouter

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.partner import DataChangeDecideIn, DataChangeOut

router = APIRouter(tags=["admin"], responses=ERRORS, dependencies=AUTH)
ADMIN = roles("admin")


@router.get("/admin/data-changes", response_model=list[DataChangeOut], openapi_extra=ADMIN)
def data_changes() -> list[DataChangeOut]:
    """Changes the Data Updater proposed. Nothing goes live until a person approves it."""
    not_built()


@router.post("/admin/data-changes/{change_id}/decide", response_model=DataChangeOut, openapi_extra=ADMIN)
def decide_data_change(change_id: str, body: DataChangeDecideIn) -> DataChangeOut:
    not_built()
