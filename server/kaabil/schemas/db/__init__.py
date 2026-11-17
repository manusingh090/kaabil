"""MongoDB document models. `ALL_DOCUMENTS` lists every collection the backend owns."""

from kaabil.schemas.db.base import EMBEDDING_DIM, CatalogDoc, Document, Embedding, Index, UserDoc
from kaabil.schemas.db.catalog import Career, EntryRoute, Institute, Skill
from kaabil.schemas.db.connect import Chat, ChatMessage, ChatReport, Opportunity
from kaabil.schemas.db.learning import Message, Profile, Thread
from kaabil.schemas.db.missions import (
    Credential,
    LedgerEntry,
    Mission,
    MissionAttempt,
    ProofCheck,
    ProofPhoto,
)
from kaabil.schemas.db.people import MentorProfile, OtpCode, SchoolClass, User
from kaabil.schemas.db.platform import AnswerLog, DataChange
from kaabil.schemas.db.schemes import EligibilityCheck, HardRule, Scheme, SchemeClause, SchemeRules
from kaabil.schemas.db.teaching import Alert, Lesson, Module, Purchase

ALL_DOCUMENTS: tuple[type[Document], ...] = (
    User,
    OtpCode,
    SchoolClass,
    MentorProfile,
    Profile,
    Thread,
    Message,
    Skill,
    Career,
    Institute,
    Scheme,
    SchemeClause,
    SchemeRules,
    EligibilityCheck,
    Mission,
    MissionAttempt,
    Credential,
    LedgerEntry,
    Opportunity,
    Chat,
    ChatMessage,
    Alert,
    Module,
    Purchase,
    AnswerLog,
    DataChange,
)

__all__ = [
    "ALL_DOCUMENTS",
    "EMBEDDING_DIM",
    "Alert",
    "AnswerLog",
    "Career",
    "CatalogDoc",
    "Chat",
    "ChatMessage",
    "ChatReport",
    "Credential",
    "DataChange",
    "Document",
    "EligibilityCheck",
    "Embedding",
    "EntryRoute",
    "HardRule",
    "Index",
    "Institute",
    "LedgerEntry",
    "Lesson",
    "MentorProfile",
    "Message",
    "Mission",
    "MissionAttempt",
    "Module",
    "Opportunity",
    "OtpCode",
    "Profile",
    "ProofCheck",
    "ProofPhoto",
    "Purchase",
    "Scheme",
    "SchemeClause",
    "SchemeRules",
    "SchoolClass",
    "Skill",
    "Thread",
    "User",
    "UserDoc",
]
