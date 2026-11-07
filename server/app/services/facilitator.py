"""Facilitator mode: class roster and talent / action flags for the teacher."""
from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Application, Classroom, Enrolment, MissionAttempt, Profile, User
from app.schemas.work import FlagOut, StudentRow
from app.services import eligibility


def roster(db: Session, teacher_id: uuid.UUID) -> list[StudentRow]:
    rows = db.execute(
        select(User, Classroom).join(Enrolment, Enrolment.student_id == User.id)
        .join(Classroom, Classroom.id == Enrolment.class_id).where(Classroom.teacher_id == teacher_id)
        .order_by(Classroom.grade, Classroom.section, User.name)
    ).all()
    out = []
    for student, klass in rows:
        profile = db.get(Profile, student.id)
        counts = dict(db.execute(select(MissionAttempt.teacher_status, func.count()).where(MissionAttempt.user_id == student.id)
                                 .group_by(MissionAttempt.teacher_status)).all())
        out.append(StudentRow(
            id=student.id, name=student.name, class_id=klass.id, grade=klass.grade, section=klass.section,
            has_profile=bool(profile and profile.skills), skills_count=len(profile.skills) if profile else 0,
            approved_missions=counts.get("approved", 0), pending_attempts=counts.get("pending", 0),
        ))
    return out


def flags(db: Session, teacher_id: uuid.UUID) -> list[FlagOut]:
    out: list[FlagOut] = []
    for row in roster(db, teacher_id):
        profile = db.get(Profile, row.id)
        if not row.has_profile:
            out.append(FlagOut(student_id=row.id, student_name=row.name, kind="no_profile",
                               message="Has not finished the Know me profile yet"))
        if row.pending_attempts:
            out.append(FlagOut(student_id=row.id, student_name=row.name, kind="pending_approval",
                               message=f"{row.pending_attempts} mission attempt(s) waiting for your review",
                               data={"count": row.pending_attempts}))
        if row.skills_count >= 5 or row.approved_missions >= 2:
            out.append(FlagOut(student_id=row.id, student_name=row.name, kind="talent",
                               message="Strong skills or missions: consider nominating", data={"skills": row.skills_count,
                                                                                              "approved_missions": row.approved_missions}))
        if profile is None:
            continue
        applied = set(db.scalars(select(Application.target_id).where(Application.user_id == row.id,
                                                                     Application.target_type == "scheme")))
        results = eligibility.check_all(db, profile.facts or {})
        unclaimed = [r for r in results if r.result == "eligible" and r.scheme_id not in applied]
        if unclaimed:
            out.append(FlagOut(student_id=row.id, student_name=row.name, kind="scholarship_unclaimed",
                               message=f"Eligible for {len(unclaimed)} scheme(s) not yet applied",
                               data={"scheme_ids": [r.scheme_id for r in unclaimed],
                                     "benefit_inr": sum(r.benefit_inr for r in unclaimed)}))
        maybes = [r for r in results if r.result == "maybe" and r.ask_fact]
        if maybes:
            out.append(FlagOut(student_id=row.id, student_name=row.name, kind="needs_fact",
                               message=f"Answer '{maybes[0].ask_fact}' to check {len(maybes)} more scheme(s)",
                               data={"ask_fact": maybes[0].ask_fact, "scheme_ids": [r.scheme_id for r in maybes]}))
    return out
