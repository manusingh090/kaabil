"""Models: what MongoDB stores, one class per collection with its indexes.

`ALL_DOCUMENTS` lists every collection the backend owns. Only repositories read and write them.
"""

from kaabil.models.base import EMBEDDING_DIM, CatalogDoc, Document, Embedding, Index, UserDoc
from kaabil.models.catalog import Career, Institute, Skill
from kaabil.models.connect import Chat, ChatMessage, ChatReport, Opportunity
from kaabil.models.learning import Message, Profile, Thread
from kaabil.models.missions import (
    Credential,
    LedgerEntry,
    Mission,
    MissionAttempt,
    ProofPhoto,
)
from kaabil.models.people import MentorProfile, OtpCode, SchoolClass, User
from kaabil.models.platform import AnswerLog, DataChange
from kaabil.models.schemes import EligibilityCheck, HardRule, Scheme, SchemeClause, SchemeRules
from kaabil.models.teaching import Alert, Module, Purchase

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
    "HardRule",
    "Index",
    "Institute",
    "LedgerEntry",
    "MentorProfile",
    "Message",
    "Mission",
    "MissionAttempt",
    "Module",
    "Opportunity",
    "OtpCode",
    "Profile",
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
