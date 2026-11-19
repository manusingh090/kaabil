"""Models: what MongoDB stores, one class per collection with its indexes.

`ALL_DOCUMENTS` lists every collection the backend owns. Only repositories read and write them.
"""

from kaabil.models.base import EMBEDDING_DIM, Document, Embedding, Index, UserDoc
from kaabil.models.catalog import Career, CareerFeedback, CareerPlan
from kaabil.models.learning import Message, Profile, Thread
from kaabil.models.people import SchoolClass, User
from kaabil.models.teaching import Alert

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
)

__all__ = [
    "ALL_DOCUMENTS",
    "EMBEDDING_DIM",
    "Alert",
    "Career",
    "CareerFeedback",
    "CareerPlan",
    "Document",
    "Embedding",
    "Index",
    "Message",
    "Profile",
    "SchoolClass",
    "Thread",
    "User",
    "UserDoc",
]
