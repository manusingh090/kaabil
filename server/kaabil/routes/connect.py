from fastapi import APIRouter

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.connect import (
    ChatMessageIn,
    ChatMessageOut,
    ChatOut,
    ChatStartIn,
    MatchesOut,
    OpportunityIn,
    OpportunityOut,
    ReportIn,
)

router = APIRouter(tags=["door openers"], responses=ERRORS, dependencies=AUTH)
IN_CHAT = roles("student", "mentor", "partner", "teacher")


@router.get("/door-openers", response_model=MatchesOut, openapi_extra=roles("student"))
def matches() -> MatchesOut:
    """Verified mentors and open opportunities from the student's own area."""
    not_built()


@router.get(
    "/opportunities",
    response_model=list[OpportunityOut],
    openapi_extra=roles("student", "teacher", "partner", "mentor", "admin"),
)
def list_opportunities(district: str | None = None) -> list[OpportunityOut]:
    not_built()


@router.post(
    "/opportunities",
    response_model=OpportunityOut,
    status_code=201,
    openapi_extra=roles("partner", "mentor", "admin"),
)
def post_opportunity(body: OpportunityIn) -> OpportunityOut:
    not_built()


@router.post("/chats", response_model=ChatOut, status_code=201, openapi_extra=roles("student"))
def start_chat(body: ChatStartIn) -> ChatOut:
    """Start a masked chat. The student's teacher is copied."""
    not_built()


@router.get("/chats", response_model=list[ChatOut], openapi_extra=IN_CHAT)
def my_chats() -> list[ChatOut]:
    not_built()


@router.get("/chats/{chat_id}/messages", response_model=list[ChatMessageOut], openapi_extra=IN_CHAT)
def chat_messages(chat_id: str) -> list[ChatMessageOut]:
    not_built()


@router.post(
    "/chats/{chat_id}/messages",
    response_model=ChatMessageOut,
    status_code=201,
    openapi_extra=roles("student", "mentor", "partner"),
)
def send_message(chat_id: str, body: ChatMessageIn) -> ChatMessageOut:
    """Phone numbers and other personal details are masked before saving."""
    not_built()


@router.post("/chats/{chat_id}/report", response_model=ChatOut, openapi_extra=roles("student"))
def report_chat(chat_id: str, body: ReportIn) -> ChatOut:
    not_built()


@router.post("/chats/{chat_id}/block", response_model=ChatOut, openapi_extra=roles("student"))
def block_chat(chat_id: str) -> ChatOut:
    not_built()
