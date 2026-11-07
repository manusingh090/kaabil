"""Endpoints: GET /teacher/class, GET /teacher/flags, POST /teacher/classes, POST /teacher/classes/{id}/students,
POST /nominations, GET /nominations"""
import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import DbDep, TeacherDep, UserDep
from app.core.errors import bad_request, forbidden, not_found
from app.core.roles import Role
from app.models import Classroom, Enrolment, Nomination, User
from app.schemas.work import FlagOut, NominationIn, NominationOut, StudentRow
from app.services import audit, facilitator
from app.services.classes import can_act_for_student

router = APIRouter(tags=["teacher"])


class ClassIn(BaseModel):
    grade: int = Field(ge=1, le=12)
    section: str = Field("A", max_length=8)


class ClassOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    grade: int
    section: str


class EnrolIn(BaseModel):
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


@router.get("/teacher/class", response_model=list[StudentRow])
def my_class(user: TeacherDep, db: DbDep) -> list[StudentRow]:
    return facilitator.roster(db, user.id)


@router.get("/teacher/flags", response_model=list[FlagOut])
def my_flags(user: TeacherDep, db: DbDep) -> list[FlagOut]:
    return facilitator.flags(db, user.id)


@router.post("/teacher/classes", response_model=ClassOut, status_code=201)
def create_class(body: ClassIn, user: TeacherDep, db: DbDep) -> ClassOut:
    if user.school_id is None:
        raise bad_request("no_school", "Set your school (PATCH /auth/me) before creating a class")
    klass = Classroom(school_id=user.school_id, grade=body.grade, section=body.section, teacher_id=user.id)
    db.add(klass)
    db.commit()
    return ClassOut(id=klass.id, school_id=klass.school_id, grade=klass.grade, section=klass.section)


@router.post("/teacher/classes/{class_id}/students", status_code=204)
def enrol(class_id: uuid.UUID, body: EnrolIn, user: TeacherDep, db: DbDep) -> None:
    klass = db.get(Classroom, class_id)
    if klass is None:
        raise not_found("Class")
    if klass.teacher_id != user.id and user.role != Role.ADMIN:
        raise forbidden("Not your class")
    for student_id in body.student_ids:
        student = db.get(User, student_id)
        if student is None or student.role != Role.STUDENT:
            raise not_found(f"Student {student_id}")
        if db.get(Enrolment, (class_id, student_id)) is None:
            db.add(Enrolment(class_id=class_id, student_id=student_id))
    db.commit()


@router.post("/nominations", response_model=NominationOut, status_code=201)
def nominate(body: NominationIn, user: TeacherDep, db: DbDep) -> NominationOut:
    if not can_act_for_student(db, user, body.student_id):
        raise forbidden("You can nominate only your own students")
    nomination = Nomination(teacher_id=user.id, **body.model_dump())
    db.add(nomination)
    audit.record(db, user.id, "nomination.create", str(body.student_id), nominated_for=f"{body.target_type}:{body.target_id}")
    db.commit()
    return NominationOut.model_validate(nomination)


@router.get("/nominations", response_model=list[NominationOut])
def list_nominations(user: UserDep, db: DbDep) -> list[NominationOut]:
    query = select(Nomination).order_by(Nomination.created_at.desc())
    if user.role == Role.STUDENT:
        query = query.where(Nomination.student_id == user.id)
    elif user.role != Role.ADMIN:
        query = query.where(Nomination.teacher_id == user.id)
    return [NominationOut.model_validate(n) for n in db.scalars(query)]
