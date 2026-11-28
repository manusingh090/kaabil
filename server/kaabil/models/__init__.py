"""Models: what MongoDB stores, one class per collection with its indexes.

`ALL_DOCUMENTS` lists every collection the backend owns. Only repositories read and write them.
"""

from kaabil.models.base import EMBEDDING_DIM, Document, Embedding, Index, UserDoc
from kaabil.models.career_money import CareerMoneyAssumptions, CareerMoneyDoc
from kaabil.models.catalog import Career, CareerFeedback, CareerPlan
from kaabil.models.files import StoredFile
from kaabil.models.forms import FormDetails, FormDoc, StudentDocument
from kaabil.models.jobs import EmployerJob, JobHire
from kaabil.models.learning import Message, Profile, Thread
from kaabil.models.mentors import (
    ChatMessage,
    Cohort,
    CohortMember,
    Conversation,
    ConversationRead,
    Endorsement,
    Mentor,
    Opening,
    Organisation,
    Referral,
)
from kaabil.models.missions import LedgerEntry, Mission, MissionTask
from kaabil.models.modules import MentorModule, ModulePurchase
from kaabil.models.money import EligibilityCheck, Scheme
from kaabil.models.notifications import Job, Notification
from kaabil.models.people import SchoolClass, User
from kaabil.models.places import District, Institute, MissionSite
from kaabil.models.teaching import Alert
from kaabil.models.translations import TextTranslation
from kaabil.models.whatsapp import WhatsAppInbound, WhatsAppStatus

ALL_DOCUMENTS: tuple[type[Document], ...] = (
    User,
    SchoolClass,
    Profile,
    Thread,
    Message,
    Alert,
    Career,
    CareerPlan,
    CareerFeedback,
    CareerMoneyDoc,
    CareerMoneyAssumptions,
    Scheme,
    EligibilityCheck,
    Mission,
    MissionTask,
    LedgerEntry,
    StoredFile,
    FormDetails,
    StudentDocument,
    FormDoc,
    Notification,
    Job,
    WhatsAppInbound,
    WhatsAppStatus,
    Organisation,
    Mentor,
    Cohort,
    CohortMember,
    Conversation,
    ChatMessage,
    ConversationRead,
    Opening,
    Endorsement,
    Referral,
    Institute,
    District,
    MissionSite,
    EmployerJob,
    JobHire,
    MentorModule,
    ModulePurchase,
    TextTranslation,
)

__all__ = [
    "ALL_DOCUMENTS",
    "EMBEDDING_DIM",
    "Alert",
    "Career",
    "CareerFeedback",
    "CareerMoneyAssumptions",
    "CareerMoneyDoc",
    "CareerPlan",
    "ChatMessage",
    "Cohort",
    "CohortMember",
    "Conversation",
    "ConversationRead",
    "District",
    "Document",
    "EligibilityCheck",
    "Embedding",
    "EmployerJob",
    "Endorsement",
    "FormDetails",
    "FormDoc",
    "Index",
    "Institute",
    "Job",
    "JobHire",
    "LedgerEntry",
    "Mentor",
    "MentorModule",
    "Message",
    "Mission",
    "MissionSite",
    "MissionTask",
    "ModulePurchase",
    "Notification",
    "Opening",
    "Organisation",
    "Profile",
    "Referral",
    "Scheme",
    "SchoolClass",
    "StoredFile",
    "StudentDocument",
    "TextTranslation",
    "Thread",
    "User",
    "UserDoc",
    "WhatsAppInbound",
    "WhatsAppStatus",
]
