"""What controllers ask FastAPI for: services, and the logged-in person with a role check."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from kaabil.core.http import ApiError, Bearer
from kaabil.services.auth_service import AuthService, Principal, make_auth_service, unauthorized
from kaabil.services.career_cost_service import CareerCostService, make_career_cost_service
from kaabil.services.career_service import CareerService, make_career_service
from kaabil.services.chat_service import ChatService
from kaabil.services.eligibility_service import EligibilityService, make_eligibility_service
from kaabil.services.employer_job_service import EmployerJobService
from kaabil.services.file_service import make_file_service
from kaabil.services.form_service import FormService, make_form_service
from kaabil.services.job_hire_service import JobHireService, make_job_hire_service
from kaabil.services.map_service import MapService, make_map_service
from kaabil.services.mentor_service import MentorService, make_mentor_service
from kaabil.services.mission_service import MissionService, make_mission_service
from kaabil.services.module_service import ModuleService, make_module_service
from kaabil.services.notification_service import NotificationService, make_notification_service
from kaabil.services.profile_service import ProfileService, make_profile_service
from kaabil.services.teacher_service import TeacherService, make_teacher_service
from kaabil.services.text_translator import TextTranslator, make_text_translator
from kaabil.services.user_service import UserService, make_user_service
from kaabil.services.whatsapp_service import WhatsAppService
from kaabil.shared.common import Lang, Role


def get_auth_service(request: Request) -> AuthService:
    return make_auth_service(request.app.state.db, request.app.state.settings)


def get_user_service(request: Request) -> UserService:
    return make_user_service(request.app.state.db)


def get_chat_service(request: Request) -> ChatService:
    service: ChatService | None = getattr(request.app.state, "chat", None)
    if service is None:
        raise ApiError(503, "ai_unavailable", "Set OPENROUTER_API_KEY to enable the Guide and Profile Agent")
    return service


def get_career_service(request: Request) -> CareerService:
    return make_career_service(request.app.state.db)


def get_career_cost_service(request: Request) -> CareerCostService:
    return make_career_cost_service(request.app.state.db)


def get_eligibility_service(request: Request) -> EligibilityService:
    return make_eligibility_service(request.app.state.db)


def get_teacher_service(request: Request) -> TeacherService:
    return make_teacher_service(request.app.state.db)


def get_text_translator(request: Request) -> TextTranslator:
    state = request.app.state
    return make_text_translator(state.db, getattr(state, "voice", None))


def get_mission_service(request: Request) -> MissionService:
    return make_mission_service(request.app.state.db, getattr(request.app.state, "vision", None))


def get_job_hire_service(request: Request) -> JobHireService:
    return make_job_hire_service(request.app.state.db, getattr(request.app.state, "vision", None))


def get_profile_service(request: Request) -> ProfileService:
    state = request.app.state
    return make_profile_service(state.db, getattr(state, "voice", None), getattr(state, "embedder", None))


def get_form_service(request: Request) -> FormService:
    state = request.app.state
    return make_form_service(
        state.db, state.settings, getattr(state, "agent_api", None), getattr(state, "voice", None)
    )


def get_map_service(request: Request) -> MapService:
    return make_map_service(request.app.state.db)


def get_mentor_service(request: Request) -> MentorService:
    state = request.app.state
    return make_mentor_service(
        state.db, getattr(state, "voice", None), make_file_service(state.db, state.settings)
    )


def get_module_service(request: Request) -> ModuleService:
    return make_module_service(request.app.state.db)


def get_notification_service(request: Request) -> NotificationService:
    return make_notification_service(request.app.state.db)


def get_whatsapp_service(request: Request) -> WhatsAppService:
    service: WhatsAppService = request.app.state.whatsapp
    return service


def get_jobs(request: Request) -> EmployerJobService:
    service: EmployerJobService = request.app.state.employer_jobs
    return service


async def current_user(
    credentials: Bearer, auth: Annotated[AuthService, Depends(get_auth_service)]
) -> Principal:
    if credentials is None:
        raise unauthorized("Log in first")
    return await auth.principal(credentials.credentials)


def require(*roles: Role) -> Callable[..., Awaitable[Principal]]:
    """A dependency that lets only these roles through (403 for anyone else)."""

    async def check(me: Annotated[Principal, Depends(current_user)]) -> Principal:
        if me.role not in roles:
            raise ApiError(403, "forbidden", "Your role may not do this")
        return me

    return check


Me = Annotated[Principal, Depends(current_user)]
Auth = Annotated[AuthService, Depends(get_auth_service)]
Users = Annotated[UserService, Depends(get_user_service)]
Student = Annotated[Principal, Depends(require("student"))]
Partner = Annotated[Principal, Depends(require("partner"))]
Jobs = Annotated[EmployerJobService, Depends(get_jobs)]
Hires = Annotated[JobHireService, Depends(get_job_hire_service)]
StudentOrPartner = Annotated[Principal, Depends(require("student", "partner"))]
Chat = Annotated[ChatService, Depends(get_chat_service)]
Careers = Annotated[CareerService, Depends(get_career_service)]
CareerCosts = Annotated[CareerCostService, Depends(get_career_cost_service)]
Money = Annotated[EligibilityService, Depends(get_eligibility_service)]
Profiles = Annotated[ProfileService, Depends(get_profile_service)]
Teacher = Annotated[Principal, Depends(require("teacher"))]
Teaching = Annotated[TeacherService, Depends(get_teacher_service)]
Missions = Annotated[MissionService, Depends(get_mission_service)]
WhatsApp = Annotated[WhatsAppService, Depends(get_whatsapp_service)]
StudentOrMentor = Annotated[Principal, Depends(require("student", "mentor"))]
Notifiable = Annotated[Principal, Depends(require("student", "teacher", "mentor"))]
Notifications = Annotated[NotificationService, Depends(get_notification_service)]
Forms = Annotated[FormService, Depends(get_form_service)]
SignedIn = Annotated[Principal, Depends(require("student", "teacher", "mentor", "partner", "admin"))]
MentorRole = Annotated[Principal, Depends(require("mentor"))]
Mentors = Annotated[MentorService, Depends(get_mentor_service)]
Modules = Annotated[ModuleService, Depends(get_module_service)]
Maps = Annotated[MapService, Depends(get_map_service)]
Texts = Annotated[TextTranslator, Depends(get_text_translator)]
ReaderLang = Annotated[
    Lang | None, Query(description="Language to show the text in; the account's if left out")
]


async def in_reader_lang(
    texts: TextTranslator,
    out: object,
    user_id: str | None,
    lang: Lang | None,
    keep: frozenset[str] = frozenset(),
) -> JSONResponse:
    """The response with its English words in the reader's language (catalogue, agent and Proof Checker
    text; ids, links, quotes and scheme names stay as they are)."""
    data = jsonable_encoder(out)
    return JSONResponse(await texts.tree(data, await texts.reader_lang(user_id, lang), keep))
