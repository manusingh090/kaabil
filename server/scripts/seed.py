"""Load data/ into the database and (optionally) create the synthetic demo district.

Usage (from server/):  python -m scripts.seed            # reference data only
                       python -m scripts.seed --demo     # + demo users (1 district, 3 schools, 6 classes, 60 students,
                                                         #   4 teachers, 5 mentors, 3 partners, 1 admin)
Demo phones are synthetic (+91 90000 xxxxx). With AUTH_PROVIDER=dev every OTP is DEV_OTP_CODE (123456).
"""
from __future__ import annotations

import argparse
from datetime import date

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.roles import Role
from app.db import Base, make_engine
from app.models import Classroom, Enrolment, Profile, School
from app.providers import Providers, build_providers
from app.services.careers import ensure_career_embeddings
from app.services.catalog import load_data_dir
from app.services.users import create_user, find_by_phone

DISTRICT = "Pune"
FIRST_NAMES = ["Pooja", "Rahul", "Sneha", "Amit", "Kavya", "Rohit", "Anjali", "Suresh", "Priya", "Vikas",
               "Neha", "Sagar", "Pallavi", "Ganesh", "Komal", "Akash", "Rutuja", "Omkar", "Shital", "Mahesh"]
LAST_NAMES = ["Patil", "Jadhav", "Shinde", "More", "Pawar", "Kale", "Gaikwad", "Deshmukh", "Kadam", "Salunkhe"]

PHONE = {
    "admin": "+919000090001",
    "teacher": "+9190001{:05d}",
    "student": "+9190000{:05d}",
    "mentor": "+9190003{:05d}",
    "partner": "+9190002{:05d}",
}
POOJA_PHONE = PHONE["student"].format(1)
TEACHER_PHONE = PHONE["teacher"].format(1)
PANCHAYAT_PHONE = PHONE["partner"].format(1)
MENTOR_PHONE = PHONE["mentor"].format(1)


def _user(db: Session, settings: Settings, phone: str, role: str, name: str, **fields):
    return find_by_phone(db, phone, settings) or create_user(db, settings, phone=phone, role=role, name=name, **fields)


def seed_demo_people(db: Session, settings: Settings) -> dict[str, int]:
    _user(db, settings, PHONE["admin"], Role.ADMIN, "District Admin", district=DISTRICT)
    partners = [("Gram Panchayat Velhe", "panchayat"), ("Pune Skills NGO", "ngo"), ("Bharat Textiles Pvt Ltd", "employer")]
    for i, (name, partner_type) in enumerate(partners, start=1):
        _user(db, settings, PHONE["partner"].format(i), Role.PARTNER, name, district=DISTRICT, partner_type=partner_type)

    schools = []
    for i, name in enumerate(["ZP School Velhe", "Govt High School Bhor", "Aided Vidyalaya Mulshi"], start=1):
        school = db.query(School).filter_by(udise_code=f"2725{i:07d}").first()
        if school is None:
            school = School(name=name, district=DISTRICT, udise_code=f"2725{i:07d}")
            db.add(school)
            db.flush()
        schools.append(school)

    teachers = [_user(db, settings, PHONE["teacher"].format(i), Role.TEACHER, f"Teacher {LAST_NAMES[i]}",
                      district=DISTRICT, school_id=schools[(i - 1) % 3].id, lang="mr") for i in range(1, 5)]

    classes = []
    for i in range(6):
        school, teacher = schools[i % 3], teachers[i % 4]
        grade, section = (9, "A") if i < 3 else (10, "A")
        klass = db.query(Classroom).filter_by(school_id=school.id, grade=grade, section=section).first()
        if klass is None:
            klass = Classroom(school_id=school.id, grade=grade, section=section, teacher_id=teacher.id)
            db.add(klass)
            db.flush()
        classes.append(klass)
    # Pooja's class (Class 10) is taught by teacher 1, which the demo uses as Phone B.
    classes[3].teacher_id = teachers[0].id
    classes[3].school_id = teachers[0].school_id

    for i in range(1, 61):
        name = "Pooja Patil" if i == 1 else f"{FIRST_NAMES[i % 20]} {LAST_NAMES[i % 10]}"
        klass = classes[3] if i == 1 else classes[i % 6]
        student = _user(db, settings, PHONE["student"].format(i), Role.STUDENT, name, district=DISTRICT,
                        school_id=klass.school_id, dob=date(2010 + (i % 2), 1 + (i % 12), 1 + (i % 27)))
        if db.get(Enrolment, (klass.id, student.id)) is None:
            db.add(Enrolment(class_id=klass.id, student_id=student.id))
        if db.get(Profile, student.id) is None:
            db.add(Profile(user_id=student.id, facts={"class": klass.grade, "school_type": "government", "gender":
                                                      "female" if i % 2 else "male"}, skills=[], interests={},
                           constraints={}))

    for i in range(1, 6):
        _user(db, settings, PHONE["mentor"].format(i), Role.MENTOR, f"Mentor {FIRST_NAMES[i + 5]}", district=DISTRICT)
    db.flush()
    return {"schools": 3, "classes": 6, "students": 60, "teachers": 4, "mentors": 5, "partners": 3, "admins": 1}


def seed(db: Session, settings: Settings, providers: Providers, demo: bool) -> dict:
    counts = load_data_dir(db, settings.data_dir)
    ensure_career_embeddings(db, providers)
    if demo:
        counts["demo"] = seed_demo_people(db, settings)
    db.commit()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="also create the synthetic demo district")
    args = parser.parse_args()
    settings = get_settings()
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        print(seed(db, settings, build_providers(settings), args.demo))


if __name__ == "__main__":
    main()
