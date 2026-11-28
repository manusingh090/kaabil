from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, Path, Query, Response, UploadFile
from fastapi.responses import JSONResponse

from kaabil.controllers.deps import MentorRole, Mentors, Profiles, ReaderLang, SignedIn, Texts, in_reader_lang
from kaabil.core.http import ERRORS, ApiError, roles
from kaabil.dto.mentors import (
    CohortDetailOut,
    CohortIn,
    CohortOut,
    CohortPatch,
    ConversationOut,
    DirectIn,
    EndorsementIn,
    EndorsementOut,
    JobOut,
    MemberDecisionIn,
    MenteeOut,
    MentorOut,
    MessageOut,
    MessagesOut,
    OpeningOut,
    ReferralIn,
    ReferralOut,
    ReferralStatusIn,
    StudentPageOut,
)
from kaabil.shared.common import Lang
from kaabil.shared.geo import GeoPoint

router = APIRouter(tags=["mentors and cohorts"], responses=ERRORS)

PEOPLE = roles("student", "mentor", "teacher")
MENTOR = roles("mentor")
Id = Annotated[str, Path(pattern=r"^[0-9a-f]{24}$")]
TextLang = Annotated[Lang, Query(description="Language to show texts and messages in")]
MAX_VOICE_BYTES = 5 * 1024 * 1024
AUDIO_TYPES = {
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/mp4",
    ".mp4": "audio/mp4",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
}


def audio_type(filename: str | None, declared: str | None) -> str:
    """Apps often send audio as application/octet-stream; then the file name's extension decides."""
    if declared and declared.startswith("audio/"):
        return declared
    ext = "." + (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    return AUDIO_TYPES.get(ext, declared or "audio/webm")


# ---------------------------------------------------------------- cohorts


@router.get("/cohorts", response_model=list[CohortOut], openapi_extra=PEOPLE)
async def find_cohorts(
    me: SignedIn,
    mentors: Mentors,
    texts: Texts,
    career: Annotated[str | None, Query(max_length=64)] = None,
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    lang: TextLang = "en",
) -> JSONResponse:
    """Cohorts ranked for you: paths in your plan, your district, your language and (with `lat`/`lon`)
    how near the mentor is. `why` lists the reasons, so you can see how Kaabil decided."""
    near = GeoPoint.at(lat, lon) if lat is not None and lon is not None else None
    return await in_reader_lang(texts, await mentors.find_cohorts(me, career, near, lang), me.id, lang)


@router.get("/cohorts/mine", response_model=list[CohortOut], openapi_extra=PEOPLE)
async def my_cohorts(me: SignedIn, mentors: Mentors, texts: Texts, lang: TextLang = "en") -> JSONResponse:
    """A mentor's own cohorts, or the cohorts a student is in (or asked to join)."""
    return await in_reader_lang(texts, await mentors.my_cohorts(me, lang), me.id, lang)


@router.get("/cohorts/{cohort_id}", response_model=CohortDetailOut, openapi_extra=PEOPLE)
async def cohort(
    cohort_id: Id, me: SignedIn, mentors: Mentors, texts: Texts, lang: TextLang = "en"
) -> JSONResponse:
    """One cohort with its mentor and members, each with their phone number, studies and paths."""
    return await in_reader_lang(texts, await mentors.cohort(me, cohort_id, lang), me.id, lang)


@router.post("/cohorts/{cohort_id}/join", response_model=CohortDetailOut, openapi_extra=roles("student"))
async def join_cohort(
    cohort_id: Id, me: SignedIn, mentors: Mentors, lang: TextLang = "en"
) -> CohortDetailOut:
    """Join (open cohort) or ask to join (the mentor accepts). Safe to repeat."""
    if me.role != "student":
        raise ApiError(403, "forbidden", "Only students join cohorts")
    return await mentors.join(me, cohort_id, lang)


@router.post("/cohorts/{cohort_id}/leave", response_model=CohortDetailOut, openapi_extra=roles("student"))
async def leave_cohort(
    cohort_id: Id, me: SignedIn, mentors: Mentors, lang: TextLang = "en"
) -> CohortDetailOut:
    return await mentors.leave(me, cohort_id, lang)


@router.post("/cohorts", response_model=CohortDetailOut, openapi_extra=MENTOR)
async def create_cohort(
    body: CohortIn, me: MentorRole, mentors: Mentors, lang: TextLang = "en"
) -> CohortDetailOut:
    """A new cohort and its group chat."""
    return await mentors.create_cohort(me, body, lang)


@router.patch("/cohorts/{cohort_id}", response_model=CohortDetailOut, openapi_extra=MENTOR)
async def update_cohort(
    cohort_id: Id, body: CohortPatch, me: MentorRole, mentors: Mentors, lang: TextLang = "en"
) -> CohortDetailOut:
    """Rename, open or close, announce-only, pin a note. Only the cohort's mentor."""
    return await mentors.update_cohort(me, cohort_id, body, lang)


@router.post(
    "/cohorts/{cohort_id}/members/{student_id}", response_model=CohortDetailOut, openapi_extra=MENTOR
)
async def decide_member(
    cohort_id: Id,
    student_id: Id,
    body: MemberDecisionIn,
    me: MentorRole,
    mentors: Mentors,
    lang: TextLang = "en",
) -> CohortDetailOut:
    """Accept a request, add a student, or remove one."""
    return await mentors.decide_member(me, cohort_id, student_id, body, lang)


# ---------------------------------------------------------------- mentors and students


@router.get("/mentors/{mentor_id}", response_model=MentorOut, openapi_extra=PEOPLE)
async def mentor(
    mentor_id: Id, me: SignedIn, mentors: Mentors, texts: Texts, lang: TextLang = "en"
) -> JSONResponse:
    """A mentor: organisation, paths, languages, what they help with, phone number and cohorts."""
    return await in_reader_lang(texts, await mentors.mentor(me, mentor_id, lang), me.id, lang)


@router.get("/mentor/students/{student_id}", response_model=StudentPageOut, openapi_extra=MENTOR)
async def student_page(
    student_id: Id,
    me: MentorRole,
    mentors: Mentors,
    profiles: Profiles,
    texts: Texts,
    lang: TextLang = "en",
) -> JSONResponse:
    """Everything about a student for their mentor: profile, studies, facts, plan, phone, endorsements."""
    try:
        profile = await profiles.get(student_id, lang)
    except ApiError:
        profile = None
    return await in_reader_lang(texts, await mentors.student_page(me, student_id, profile, lang), me.id, lang)


# ---------------------------------------------------------------- chats


@router.get("/conversations", response_model=list[ConversationOut], openapi_extra=PEOPLE)
async def conversations(me: SignedIn, mentors: Mentors, lang: TextLang = "en") -> list[ConversationOut]:
    """Your group and one-to-one chats, newest first, with unread counts."""
    return await mentors.conversations(me, lang)


@router.post(
    "/conversations/direct", response_model=ConversationOut, openapi_extra=roles("student", "mentor")
)
async def direct(body: DirectIn, me: SignedIn, mentors: Mentors, lang: TextLang = "en") -> ConversationOut:
    """Open the one-to-one chat between a mentor and a student (made the first time)."""
    return await mentors.direct(me, body.user_id, lang)


@router.get("/conversations/{conversation_id}/messages", response_model=MessagesOut, openapi_extra=PEOPLE)
async def messages(
    conversation_id: Id,
    me: SignedIn,
    mentors: Mentors,
    after: Annotated[
        datetime | None, Query(description="Only messages after this (the last server_time)")
    ] = None,
    lang: TextLang = "en",
) -> MessagesOut:
    """Messages oldest first, each in your language. Poll with `after` while the chat is open."""
    return await mentors.messages(me, conversation_id, after, lang)


@router.post("/conversations/{conversation_id}/messages", response_model=MessageOut, openapi_extra=PEOPLE)
async def send(
    conversation_id: Id,
    me: SignedIn,
    mentors: Mentors,
    text: Annotated[str | None, Form(max_length=2000)] = None,
    lang: Annotated[Lang | None, Form()] = None,
    audio: Annotated[UploadFile | None, File(description="A voice note (webm, ogg, m4a, wav, mp3)")] = None,
) -> MessageOut:
    """Send text or a voice note. It is translated once for every language in the chat; a voice note is
    also written out as text."""
    clip = None
    if audio is not None:
        clip = await audio.read(MAX_VOICE_BYTES + 1)
        if len(clip) > MAX_VOICE_BYTES:
            raise ApiError(413, "audio_too_large", "Voice notes must be at most 5 MB")
    return await mentors.send(
        me,
        conversation_id,
        text=text,
        lang=lang,
        audio=clip,
        filename=(audio.filename or "voice.webm") if audio else "voice.webm",
        content_type=audio_type(audio.filename, audio.content_type) if audio else "audio/webm",
    )


@router.get(
    "/conversations/{conversation_id}/audio/{message_id}",
    response_class=Response,
    responses={200: {"content": {"audio/webm": {}}, "description": "The voice note"}},
    openapi_extra=roles("public"),
)
async def voice_note(conversation_id: Id, message_id: Id, mentors: Mentors) -> Response:
    """Play a voice note. A plain link (both ids are unguessable) so the app's audio player can open it
    without a login header; demo build, open by design."""
    data, content_type = await mentors.audio(conversation_id, message_id)
    return Response(content=data, media_type=content_type, headers={"Cache-Control": "private, max-age=300"})


# ---------------------------------------------------------------- openings, endorsements, referrals


@router.get("/openings", response_model=list[OpeningOut], openapi_extra=PEOPLE)
async def openings(
    me: SignedIn,
    mentors: Mentors,
    texts: Texts,
    career: Annotated[str | None, Query(max_length=64)] = None,
    lang: ReaderLang = None,
) -> JSONResponse:
    """Jobs, internships and tasks from organisations; for a student, those on their plan's paths first."""
    return await in_reader_lang(texts, await mentors.openings(me, career), me.id, lang)


@router.post("/endorsements", response_model=EndorsementOut, openapi_extra=MENTOR)
async def endorse(body: EndorsementIn, me: MentorRole, mentors: Mentors) -> EndorsementOut:
    """Vouch for a student's skill; it shows next to their Kaabil Card. Repeating updates the note."""
    return await mentors.endorse(me, body)


@router.get("/mentor/jobs", response_model=list[JobOut], openapi_extra=MENTOR)
async def mentor_jobs(
    me: MentorRole, mentors: Mentors, texts: Texts, lang: ReaderLang = None
) -> JSONResponse:
    """Every job the mentor can refer mentees to, in one list: organisations' openings and employers'
    vacancies published from WhatsApp. Those on the mentor's paths and in their district first; each
    lists the mentees already referred to it."""
    return await in_reader_lang(texts, await mentors.jobs(me), me.id, lang)


@router.get("/mentor/mentees", response_model=list[MenteeOut], openapi_extra=MENTOR)
async def mentees(me: MentorRole, mentors: Mentors, texts: Texts, lang: TextLang = "en") -> JSONResponse:
    """The students under the mentor: members of their groups (in the order they joined), then students in
    one-to-one chats, each with their groups, whether the card is made, approved missions, photos waiting
    for this mentor, referrals and vouched skills. Demo build: phone numbers included."""
    return await in_reader_lang(texts, await mentors.mentees(me, lang), me.id, lang)


@router.post("/referrals", response_model=ReferralOut, openapi_extra=MENTOR)
async def refer(body: ReferralIn, me: MentorRole, mentors: Mentors, lang: TextLang = "en") -> ReferralOut:
    """Refer a mentee to a job: an opening (`opening_id`) or an employer's vacancy (`employer_job_id`).
    403 `not_your_mentee` for a student outside the mentor's groups and chats. The student is told in
    the app. Referring the same mentee to the same job again returns the first referral."""
    return await mentors.refer(me, body, lang)


@router.get("/referrals", response_model=list[ReferralOut], openapi_extra=roles("student", "mentor"))
async def referrals(me: SignedIn, mentors: Mentors, texts: Texts, lang: TextLang = "en") -> JSONResponse:
    """A mentor's referrals, or the referrals a student got."""
    return await in_reader_lang(texts, await mentors.referrals(me, lang), me.id, lang)


@router.patch(
    "/referrals/{referral_id}", response_model=ReferralOut, openapi_extra=roles("student", "mentor")
)
async def set_referral(
    referral_id: Id, body: ReferralStatusIn, me: SignedIn, mentors: Mentors, lang: TextLang = "en"
) -> ReferralOut:
    """Update how a referral is going (seen, applied, selected, not selected)."""
    return await mentors.set_referral(me, referral_id, body, lang)
