from datetime import date
from enum import StrEnum


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    MENTOR = "mentor"
    PARTNER = "partner"
    ADMIN = "admin"


# Mentors are created by teacher invite; partners and admins by an admin or the seed script.
SELF_SIGNUP_ROLES = frozenset({Role.STUDENT, Role.TEACHER})


def age_on(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def is_minor(dob: date | None, today: date | None = None) -> bool:
    """Unknown age counts as a minor: payouts are the risky direction."""
    if dob is None:
        return True
    return age_on(dob, today or date.today()) < 18
