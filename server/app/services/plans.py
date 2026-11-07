"""Weekly plan builder: deterministic, grounded in real course and exam rows."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.models import Career, Course, Exam, Plan

MAX_WEEKS = 12
MAX_COURSES = 4


def _relevant_courses(db: Session, career: Career) -> list[Course]:
    skills = set(career.skill_ids or [])
    scored = [(len(skills & set(c.skill_ids or [])), c) for c in db.scalars(select(Course))]
    scored = [(overlap, c) for overlap, c in scored if overlap]
    scored.sort(key=lambda pair: (-pair[0], pair[1].nsqf_level or 0, pair[1].hours or 0, pair[1].id))
    return [c for _, c in scored[:MAX_COURSES]]


def build_weeks(courses: list[Course], exams: list[Exam], weekly_hours: int, start: date) -> list[dict]:
    weeks: list[dict] = []

    def week(idx: int) -> dict:
        while len(weeks) < idx:
            n = len(weeks) + 1
            weeks.append({"week": n, "starts_on": (start + timedelta(weeks=n - 1)).isoformat(), "tasks": [], "milestones": []})
        return weeks[idx - 1]

    current, budget = 1, weekly_hours
    for course in courses:
        remaining = max(course.hours or weekly_hours, 1)
        while remaining > 0 and current <= MAX_WEEKS:
            portion = min(remaining, budget)
            week(current)["tasks"].append({
                "type": "course", "course_id": course.id, "title": course.title, "provider": course.provider,
                "url": course.url, "hours": portion,
            })
            remaining -= portion
            budget -= portion
            if budget == 0:
                current, budget = current + 1, weekly_hours
    for exam in exams:
        for kind, when in (("exam_apply_by", exam.apply_by), ("exam_date", exam.exam_date)):
            if when is None or when < start:
                continue
            idx = (when - start).days // 7 + 1
            if idx <= MAX_WEEKS:
                week(idx)["milestones"].append({"type": kind, "exam_id": exam.id, "name": exam.name, "date": when.isoformat()})
    if not weeks:
        week(1)
    return weeks


def build_plan(db: Session, user_id: uuid.UUID, career_id: str, weekly_hours: int, start: date | None = None) -> Plan:
    career = db.get(Career, career_id)
    if career is None:
        raise not_found("Career")
    start = start or date.today()
    exams = [e for e in db.scalars(select(Exam).order_by(Exam.apply_by)) if career.id in (e.career_ids or [])]
    plan = Plan(user_id=user_id, career_id=career.id, weeks=build_weeks(_relevant_courses(db, career), exams, weekly_hours, start))
    db.add(plan)
    db.flush()
    return plan
