"""Importing this package registers every table on app.db.Base.metadata."""
from app.models.catalog import Career, Course, Exam, Scheme, Skill
from app.models.commerce import Lesson, Module, Purchase, WalletEntry
from app.models.connect import Application, Listing, Message, Nomination, Thread
from app.models.learning import Plan, Profile
from app.models.missions import Credential, Mission, MissionAttempt
from app.models.platform import AuditLog, ChangeRequest, Event, LlmCache
from app.models.users import Classroom, Consent, Enrolment, Mentor, School, User

__all__ = [
    "Application", "AuditLog", "Career", "ChangeRequest", "Classroom", "Consent", "Course", "Credential",
    "Enrolment", "Event", "Exam", "Lesson", "Listing", "LlmCache", "Mentor", "Message", "Mission",
    "MissionAttempt", "Module", "Nomination", "Plan", "Profile", "Purchase", "Scheme", "School", "Skill",
    "Thread", "User", "WalletEntry",
]
