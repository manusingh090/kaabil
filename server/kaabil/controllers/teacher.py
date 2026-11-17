from fastapi import APIRouter

from kaabil.core.http import AUTH, ERRORS, not_built, roles
from kaabil.dto.teacher import AlertOut, ClassIn, ClassOut, ProfileReviewOut, ProfileVerifyIn

router = APIRouter(tags=["teacher"], responses=ERRORS, dependencies=AUTH)
TEACHER = roles("teacher")


@router.post("/teacher/classes", response_model=ClassOut, status_code=201, openapi_extra=TEACHER)
def create_class(body: ClassIn) -> ClassOut:
    """Create a class; students join it with its code."""
    not_built()


@router.get("/teacher/profiles", response_model=list[ProfileReviewOut], openapi_extra=TEACHER)
def profiles_to_verify() -> list[ProfileReviewOut]:
    """Profiles the teacher's students agreed to, waiting for the teacher's check."""
    not_built()


@router.post("/teacher/profiles/{student_id}/verify", response_model=ProfileReviewOut, openapi_extra=TEACHER)
def verify_profile(student_id: str, body: ProfileVerifyIn) -> ProfileReviewOut:
    """Verify the student's claims before the Kaabil Card can be shared."""
    not_built()


@router.get("/teacher/alerts", response_model=list[AlertOut], openapi_extra=TEACHER)
def open_alerts() -> list[AlertOut]:
    """Distressed students and profiles to verify, for the teacher's own students."""
    not_built()


@router.post("/teacher/alerts/{alert_id}/close", response_model=AlertOut, openapi_extra=TEACHER)
def close_alert(alert_id: str) -> AlertOut:
    not_built()
