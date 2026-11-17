"""Models: what MongoDB stores, one class per collection with its indexes.

`ALL_DOCUMENTS` lists every collection the backend owns. Only repositories read and write them.
"""

from kaabil.models.base import EMBEDDING_DIM, Document, Embedding, Index, UserDoc
from kaabil.models.learning import Message, Profile, Thread
from kaabil.models.people import OtpCode, SchoolClass, User
from kaabil.models.teaching import Alert

ALL_DOCUMENTS: tuple[type[Document], ...] = (User, OtpCode, SchoolClass, Profile, Thread, Message, Alert)

__all__ = [
    "ALL_DOCUMENTS",
    "EMBEDDING_DIM",
    "Alert",
    "Document",
    "Embedding",
    "Index",
    "Message",
    "OtpCode",
    "Profile",
    "SchoolClass",
    "Thread",
    "User",
    "UserDoc",
]
