"""Teacher-student relationships (who may see or act for whom)."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.roles import Role
from app.models import Classroom, Enrolment, User


def student_ids_for_teacher(db: Session, teacher_id: uuid.UUID) -> set[uuid.UUID]:
    rows = db.execute(
        select(Enrolment.student_id).join(Classroom, Classroom.id == Enrolment.class_id).where(Classroom.teacher_id == teacher_id)
    )
    return {r[0] for r in rows}


def teacher_ids_for_student(db: Session, student_id: uuid.UUID) -> set[uuid.UUID]:
    rows = db.execute(
        select(Classroom.teacher_id).join(Enrolment, Enrolment.class_id == Classroom.id).where(Enrolment.student_id == student_id)
    )
    return {r[0] for r in rows if r[0] is not None}


def can_act_for_student(db: Session, actor: User, student_id: uuid.UUID) -> bool:
    if actor.id == student_id or actor.role == Role.ADMIN:
        return True
    return actor.role == Role.TEACHER and student_id in student_ids_for_teacher(db, actor.id)
