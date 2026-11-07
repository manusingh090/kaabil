"""Shared fixtures. Every test gets a fresh app on its own in-memory SQLite DB, with no external keys.

The catalog below is SYNTHETIC test data (not real schemes or wages). Real data lives in data/ (workstream E).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date

os.environ.setdefault("ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("LLM_PROVIDER", "fake")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.core.roles import Role  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Career, Classroom, Course, Enrolment, Exam, Profile, Scheme, School, Skill  # noqa: E402
from app.services.users import create_user  # noqa: E402

NMMSS_RULE = {"and": [
    {"in": [{"var": "class"}, [9, 10, 11, 12]]},
    {"in": [{"var": "school_type"}, ["government", "aided", "local_body"]]},
    {"<=": [{"var": "family_income"}, 350000]},
    {"==": [{"var": "nmms_exam_passed"}, True]},
]}


@pytest.fixture
def settings(tmp_path) -> Settings:
    data = tmp_path / "data"
    data.mkdir()
    (data / "common_careers.json").write_text('["tailor"]', encoding="utf-8")
    return Settings(
        _env_file=None, env="test", database_url="sqlite:///:memory:", storage_dir=tmp_path / "storage", data_dir=data,
        llm_provider="fake", auth_provider="dev", public_base_url="http://testserver", whatsapp_app_secret="wa-secret",
        whatsapp_verify_token="verify-me", razorpay_webhook_secret="rzp-secret",
    )


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(app, client):
    session = app.state.sessionmaker()
    yield session
    session.close()


@pytest.fixture
def providers(app):
    return app.state.providers


@dataclass
class Person:
    id: object
    headers: dict
    phone: str


def make_person(db, settings, role: str, phone: str, name: str = "", **fields) -> Person:
    user = create_user(db, settings, phone=phone, role=role, name=name or role.title(), **fields)
    db.commit()
    return Person(user.id, {"Authorization": f"Bearer {create_access_token(user.id, user.role, settings)}"}, phone)


@pytest.fixture
def people(db, settings):
    """A school with one class: teacher T teaches students S (minor, Pooja) and A (adult); teacher T2 has no class."""
    school = School(name="ZP School", district="Pune", udise_code="27250000001")
    db.add(school)
    db.flush()
    t = make_person(db, settings, Role.TEACHER, "+919000100001", "Teacher One", school_id=school.id)
    t2 = make_person(db, settings, Role.TEACHER, "+919000100002", "Teacher Two", school_id=school.id)
    s = make_person(db, settings, Role.STUDENT, "+919000000001", "Pooja", district="Pune", school_id=school.id,
                    dob=date(2010, 5, 1))
    a = make_person(db, settings, Role.STUDENT, "+919000000002", "Arjun", district="Pune", school_id=school.id,
                    dob=date(2004, 1, 1))
    s_other = make_person(db, settings, Role.STUDENT, "+919000000003", "Other", district="Pune")
    partner = make_person(db, settings, Role.PARTNER, "+919000200001", "Panchayat", district="Pune")
    partner2 = make_person(db, settings, Role.PARTNER, "+919000200002", "Employer", district="Pune")
    admin = make_person(db, settings, Role.ADMIN, "+919000090001", "Admin")
    klass = Classroom(school_id=school.id, grade=10, section="A", teacher_id=t.id)
    db.add(klass)
    db.flush()
    db.add_all([Enrolment(class_id=klass.id, student_id=s.id), Enrolment(class_id=klass.id, student_id=a.id)])
    db.commit()
    return {"teacher": t, "teacher2": t2, "student": s, "adult": a, "outsider": s_other, "partner": partner,
            "partner2": partner2, "admin": admin, "class_id": klass.id, "school_id": school.id}


@pytest.fixture
def catalog(db):
    db.add_all([
        Skill(id="stitching", name_en="stitching", name_hi="सिलाई", name_mr="शिवणकाम", synonyms=["silai", "sewing"]),
        Skill(id="design", name_en="design", name_hi="डिज़ाइन", name_mr="डिझाइन", synonyms=["kadhai", "rangoli"]),
        Skill(id="accounts", name_en="accounts", name_hi="हिसाब", name_mr="हिशोब", synonyms=["hisaab"]),
        Skill(id="wiring", name_en="wiring", name_hi="वायरिंग", name_mr="वायरिंग", synonyms=["bijli"]),
        Skill(id="caring", name_en="caring", name_hi="देखभाल", name_mr="काळजी", synonyms=["dekhbhal"]),
    ])
    careers = [
        ("textile_designer", "Textile designer", "टेक्सटाइल डिज़ाइनर", ["design", "stitching"], 12, 30000, 12000, 35000, "high", False),
        ("tailor", "Tailor", "दर्ज़ी", ["stitching"], 3, 5000, 8000, 15000, "medium", False),
        ("electrician", "Electrician", "इलेक्ट्रीशियन", ["wiring"], 12, 15000, 12000, 30000, "high", False),
        ("accountant", "Accounts assistant", "लेखा सहायक", ["accounts"], 6, 10000, 11000, 28000, "medium", False),
        ("nurse", "Nursing assistant", "नर्सिंग सहायक", ["caring"], 18, 60000, 13000, 40000, "high", True),
        ("fashion_merch", "Fashion merchandiser", "फैशन मर्चेंडाइज़र", ["design", "accounts"], 24, 150000, 18000, 60000, "high", True),
    ]
    for cid, en, hi, skills, months, cost, entry, w5, demand, migrate in careers:
        db.add(Career(id=cid, title_en=en, title_hi=hi, skill_ids=skills, train_months=months, train_cost_inr=cost,
                      entry_wage_month_inr=entry, wage_5y_month_inr=w5, demand_tag=demand, needs_migration=migrate))
    db.add_all([
        Course(id="c_silai", provider="SkillIndia", title="Sewing machine operator", url="https://example.org/c1",
               hours=8, nsqf_level=3, skill_ids=["stitching"]),
        Course(id="c_design", provider="SWAYAM", title="Basics of textile design", url="https://example.org/c2",
               hours=6, nsqf_level=4, skill_ids=["design"]),
        Exam(id="e_nift", name="Design entrance", career_ids=["textile_designer"], apply_by=date(2099, 1, 10),
             exam_date=date(2099, 2, 10), url="https://example.org/e1"),
        Scheme(id="nmmss", name="NMMSS (test copy)", benefit_inr=12000, rule=NMMSS_RULE,
               facts_needed=["class", "school_type", "family_income", "nmms_exam_passed"],
               documents=["income_certificate", "school_bonafide"], apply_url="https://scholarships.gov.in",
               source_url="https://example.org/nmmss", deadline=date.today()),
        Scheme(id="girls_bonus", name="Girl student bonus (synthetic)", benefit_inr=5000,
               rule={"and": [{"==": [{"var": "gender"}, "female"]}, {">=": [{"var": "class"}, 9]}]},
               facts_needed=["gender", "class"], documents=["aadhaar"]),
        Scheme(id="college_only", name="College grant (synthetic)", benefit_inr=20000,
               rule={">=": [{"var": "class"}, 13]}, facts_needed=["class"], documents=[]),
    ])
    db.commit()


def set_facts(db, user_id, **facts):
    profile = db.get(Profile, user_id) or Profile(user_id=user_id, facts={}, skills=[], interests={}, constraints={})
    profile.facts = {**(profile.facts or {}), **facts}
    db.merge(profile)
    db.commit()


class StubLLM:
    """Returns queued JSON strings and records every prompt it received."""

    name = "stub"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, system: str, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
