"""Employer talent pool: verified skills in a district, as counts only (k-anonymity, no identities)."""
from __future__ import annotations

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.roles import Role
from app.models import Credential, Profile, Skill, User
from app.schemas.work import TalentPoolOut, TalentSkill

MIN_COUNT = 3  # counts below this are hidden so no individual student can be singled out


def _safe(n: int) -> int | None:
    return n if n >= MIN_COUNT else None


def talent_pool(db: Session, district: str | None) -> TalentPoolOut:
    query = select(User.id).where(User.role == Role.STUDENT)
    if district:
        query = query.where(User.district == district)
    student_ids = set(db.scalars(query))

    verified: Counter[str] = Counter()
    verified_students: set = set()
    for cred in db.scalars(select(Credential).where(Credential.user_id.in_(student_ids))):
        skill_id = ((cred.vc or {}).get("credentialSubject", {}).get("skill") or {}).get("id")
        if skill_id:
            verified[skill_id] += 1
            verified_students.add(cred.user_id)

    declared: Counter[str] = Counter()
    for profile in db.scalars(select(Profile).where(Profile.user_id.in_(student_ids))):
        for skill_id in {s.get("skill_id") for s in profile.skills or [] if s.get("skill_id")}:
            declared[skill_id] += 1

    names = {s.id: s.name_en for s in db.scalars(select(Skill))}
    skills = [
        TalentSkill(skill_id=sid, name=names.get(sid, sid), verified_credentials=_safe(verified[sid]),
                    students_with_skill=_safe(declared[sid]))
        for sid in sorted(set(verified) | set(declared), key=lambda s: (-verified[s], -declared[s], s))
    ]
    return TalentPoolOut(district=district, students=len(student_ids), verified_students=_safe(len(verified_students)),
                         skills=skills)
