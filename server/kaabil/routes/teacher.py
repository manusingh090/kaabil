from fastapi import APIRouter

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.missions import AttemptOut
from kaabil.schemas.api.teacher import (
    AlertOut,
    CheckDecideIn,
    CheckReviewOut,
    ClassIn,
    ClassOut,
    ClassViewOut,
    ModuleIn,
    ModuleOut,
    ProfileReviewOut,
    ProfileVerifyIn,
)

router = APIRouter(tags=["teacher"], responses=ERRORS, dependencies=AUTH)
TEACHER = roles("teacher")


@router.post("/teacher/classes", response_model=ClassOut, status_code=201, openapi_extra=TEACHER)
def create_class(body: ClassIn) -> ClassOut:
    not_built()


@router.get("/teacher/classes/{class_id}", response_model=ClassViewOut, openapi_extra=TEACHER)
def class_view(class_id: str) -> ClassViewOut:
    """The class at a glance, with the Teacher Helper's summary (a suggestion only)."""
    not_built()


@router.get("/teacher/profiles", response_model=list[ProfileReviewOut], openapi_extra=TEACHER)
def profiles_to_verify() -> list[ProfileReviewOut]:
    not_built()


@router.post("/teacher/profiles/{student_id}/verify", response_model=ProfileReviewOut, openapi_extra=TEACHER)
def verify_profile(student_id: str, body: ProfileVerifyIn) -> ProfileReviewOut:
    """Verify the student's claims before the Kaabil Card can be shared."""
    not_built()


@router.get("/teacher/attempts", response_model=list[AttemptOut], openapi_extra=TEACHER)
def attempts_to_sign() -> list[AttemptOut]:
    not_built()


@router.get("/teacher/checks", response_model=list[CheckReviewOut], openapi_extra=TEACHER)
def checks_to_decide() -> list[CheckReviewOut]:
    """Eligibility checks where the AI and the rules disagreed."""
    not_built()


@router.post("/teacher/checks/{check_id}/decide", response_model=CheckReviewOut, openapi_extra=TEACHER)
def decide_check(check_id: str, body: CheckDecideIn) -> CheckReviewOut:
    not_built()


@router.get("/teacher/alerts", response_model=list[AlertOut], openapi_extra=TEACHER)
def open_alerts() -> list[AlertOut]:
    """Distress, talent, reports and big choices for the teacher's own students."""
    not_built()


@router.post("/teacher/alerts/{alert_id}/close", response_model=AlertOut, openapi_extra=TEACHER)
def close_alert(alert_id: str) -> AlertOut:
    not_built()


@router.get("/teacher/modules", response_model=list[ModuleOut], openapi_extra=TEACHER)
def my_modules() -> list[ModuleOut]:
    not_built()


@router.post("/teacher/modules", response_model=ModuleOut, status_code=201, openapi_extra=TEACHER)
def create_module(body: ModuleIn) -> ModuleOut:
    not_built()


@router.post("/teacher/modules/{module_id}/publish", response_model=ModuleOut, openapi_extra=TEACHER)
def publish_module(module_id: str) -> ModuleOut:
    not_built()


@router.get(
    "/modules",
    response_model=list[ModuleOut],
    openapi_extra=roles("student", "teacher", "partner", "mentor", "admin"),
)
def published_modules() -> list[ModuleOut]:
    not_built()
