from fastapi import APIRouter

from kaabil.controllers.deps import Teacher, Teaching
from kaabil.core.http import ERRORS, roles
from kaabil.dto.teacher import (
    AlertOut,
    ClassIn,
    ClassOut,
    ProfileReviewOut,
    ProfileVerifyIn,
    StudentDetailOut,
    StudentOut,
)

router = APIRouter(tags=["teacher"], responses=ERRORS)
TEACHER = roles("teacher")


@router.post("/teacher/classes", response_model=ClassOut, status_code=201, openapi_extra=TEACHER)
async def create_class(body: ClassIn, me: Teacher, teaching: Teaching) -> ClassOut:
    """Create a class; students join it with its 6-character code (`POST /me/class`)."""
    return await teaching.create_class(me.id, body)


@router.get("/teacher/classes", response_model=list[ClassOut], openapi_extra=TEACHER)
async def my_classes(me: Teacher, teaching: Teaching) -> list[ClassOut]:
    """The teacher's classes with their join codes, oldest first."""
    return await teaching.classes(me.id)


@router.get("/teacher/students", response_model=list[StudentOut], openapi_extra=TEACHER)
async def my_students(me: Teacher, teaching: Teaching, class_id: str | None = None) -> list[StudentOut]:
    """Students in the teacher's classes (or one class with `class_id`), newest first: Know me status,
    class or course and place, path count, scholarship counts, open alerts. No private answers."""
    return await teaching.students(me.id, class_id)


@router.get("/teacher/students/{student_id}", response_model=StudentDetailOut, openapi_extra=TEACHER)
async def one_student(student_id: str, me: Teacher, teaching: Teaching) -> StudentDetailOut:
    """One of the teacher's students: the five Know me fields, card, paths, scholarship statuses (no
    reasons, which can reveal private answers) and open alerts. 404 for a student in another class."""
    return await teaching.student(me.id, student_id)


@router.get("/teacher/profiles", response_model=list[ProfileReviewOut], openapi_extra=TEACHER)
async def profiles_to_verify(me: Teacher, teaching: Teaching) -> list[ProfileReviewOut]:
    """Profiles of the teacher's students that wait for the teacher's check, oldest first."""
    return await teaching.profiles_to_check(me.id)


@router.post("/teacher/profiles/{student_id}/verify", response_model=ProfileReviewOut, openapi_extra=TEACHER)
async def verify_profile(
    student_id: str, body: ProfileVerifyIn, me: Teacher, teaching: Teaching
) -> ProfileReviewOut:
    """Verify the profile (the Kaabil Card shows "verified") or ask for changes with a note.
    Only for a profile that waits for a check (409 otherwise); closes its "profile to verify" alert."""
    return await teaching.decide(me.id, student_id, body)


@router.get("/teacher/alerts", response_model=list[AlertOut], openapi_extra=TEACHER)
async def open_alerts(me: Teacher, teaching: Teaching) -> list[AlertOut]:
    """Open alerts about the teacher's own students: distress, profiles to verify, scholarship checks."""
    return await teaching.alerts(me.id)


@router.post("/teacher/alerts/{alert_id}/close", response_model=AlertOut, openapi_extra=TEACHER)
async def close_alert(alert_id: str, me: Teacher, teaching: Teaching) -> AlertOut:
    """Mark an alert as handled. Safe to repeat."""
    return await teaching.close_alert(me.id, alert_id)
