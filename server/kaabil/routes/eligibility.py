from fastapi import APIRouter

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.eligibility import EligibilityCheckIn, EligibilityCheckOut, SchemeOut

router = APIRouter(tags=["eligibility"], responses=ERRORS)


@router.get(
    "/schemes",
    response_model=list[SchemeOut],
    dependencies=AUTH,
    openapi_extra=roles("student", "teacher", "partner", "mentor", "admin"),
)
def list_schemes() -> list[SchemeOut]:
    not_built()


@router.get(
    "/schemes/{scheme_id}",
    response_model=SchemeOut,
    dependencies=AUTH,
    openapi_extra=roles("student", "teacher", "partner", "mentor", "admin"),
)
def get_scheme(scheme_id: str) -> SchemeOut:
    not_built()


@router.post(
    "/eligibility/check",
    response_model=EligibilityCheckOut,
    dependencies=AUTH,
    openapi_extra=roles("student"),
)
def check_eligibility(body: EligibilityCheckIn) -> EligibilityCheckOut:
    """Each criterion judged with its clause; hard rules can veto; disagreements go to the teacher."""
    not_built()
