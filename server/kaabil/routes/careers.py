from fastapi import APIRouter, status

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.careers import CareerDetailOut, CareerOptionsOut, NotAFitIn

router = APIRouter(tags=["careers"], responses=ERRORS)


@router.get(
    "/careers/options", response_model=CareerOptionsOut, dependencies=AUTH, openapi_extra=roles("student")
)
def career_options() -> CareerOptionsOut:
    """Every career that fits the student's profile, from the checked catalogue."""
    not_built()


@router.get(
    "/careers/{career_id}",
    response_model=CareerDetailOut,
    dependencies=AUTH,
    openapi_extra=roles("student", "teacher", "partner", "mentor", "admin"),
)
def career_detail(career_id: str) -> CareerDetailOut:
    not_built()


@router.post(
    "/careers/{career_id}/not-a-fit",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=AUTH,
    openapi_extra=roles("student"),
)
def not_a_fit(career_id: str, body: NotAFitIn) -> None:
    """'This doesn't fit' button."""
    not_built()
