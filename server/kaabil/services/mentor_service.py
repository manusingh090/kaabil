"""Mentors and cohorts (PLAN_NEXT 4.4): find a cohort that fits, group and one-to-one chats translated
for each reader, endorsements on the Kaabil Card and referrals to openings.

Demo build, open by design: any signed-in user may look at cohorts, members and mentor pages, and phone
numbers are shown so people can call each other. Only taking part (posting, endorsing, referring,
deciding on members) is limited to the people involved.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from kaabil.core.http import ApiError
from kaabil.dto.mentors import (
    CohortDetailOut,
    CohortIn,
    CohortOut,
    CohortPatch,
    ConversationOut,
    EndorsementIn,
    JobOut,
    MemberDecisionIn,
    MemberOut,
    MenteeOut,
    MentorBrief,
    MentorOut,
    MessageOut,
    MessagesOut,
    OpeningOut,
    OrganisationOut,
    PersonOut,
    ReferralIn,
    ReferralOut,
    ReferralStatusIn,
    SenderOut,
    StudentPageOut,
)
from kaabil.dto.profile import EndorsementOut, ProfileOut
from kaabil.integrations.sarvam import SarvamError
from kaabil.models import (
    ChatMessage,
    Cohort,
    Conversation,
    EmployerJob,
    Endorsement,
    Mentor,
    Opening,
    Organisation,
    Referral,
    User,
)
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.conversation_repository import ConversationRepository
from kaabil.repositories.employer_job_repository import EmployerJobRepository
from kaabil.repositories.mentor_repository import MentorRepository
from kaabil.repositories.mission_repository import MissionRepository
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.auth_service import Principal
from kaabil.services.file_service import FileService
from kaabil.services.notification_service import NotificationService, make_notification_service
from kaabil.services.voice_service import AudioTooLong, VoiceService
from kaabil.shared.common import Lang, Role, utcnow
from kaabil.shared.domain import Studies
from kaabil.shared.geo import GeoPoint, km_between
from kaabil.shared.mentors import MemberStatus

log = logging.getLogger(__name__)
LANGS: tuple[Lang, ...] = ("hi", "mr", "en")


WHY: dict[str, dict[Lang, str]] = {
    "paths": {"en": "Same paths as your plan: ", "hi": "आपकी योजना के रास्ते: ", "mr": "तुमच्या योजनेतील मार्ग: "},
    "district": {
        "en": "In your district ({district})",
        "hi": "आपके ज़िले में ({district})",
        "mr": "तुमच्या जिल्ह्यात ({district})",
    },
    "speaks_hi": {"en": "Speaks Hindi", "hi": "हिंदी बोलते हैं", "mr": "हिंदी बोलतात"},
    "speaks_mr": {"en": "Speaks Marathi", "hi": "मराठी बोलते हैं", "mr": "मराठी बोलतात"},
    "speaks_en": {"en": "Speaks English", "hi": "अंग्रेज़ी बोलते हैं", "mr": "इंग्रजी बोलतात"},
    "km": {"en": "Mentor about {km} km away", "hi": "मेंटर लगभग {km} km दूर", "mr": "मार्गदर्शक सुमारे {km} km दूर"},
    "open": {"en": "Open: you can join at once", "hi": "खुला: अभी जुड़ सकते हैं", "mr": "खुला: लगेच सामील होऊ शकता"},
}
"""How Kaabil decided, in the reader's language (cohort suggestions)."""


def not_found(what: str) -> ApiError:
    return ApiError(404, f"{what}_not_found", f"No {what.replace('_', ' ')} with this id")


class MentorService:
    def __init__(
        self,
        mentors: MentorRepository,
        chats: ConversationRepository,
        users: UserRepository,
        profiles: ProfileRepository,
        careers: CareerRepository,
        notifications: NotificationService | None = None,
        voice: VoiceService | None = None,
        files: FileService | None = None,
        jobs: EmployerJobRepository | None = None,
        missions: MissionRepository | None = None,
    ) -> None:
        self._jobs = jobs
        self._missions = missions
        self._mentors = mentors
        self._chats = chats
        self._users = users
        self._profiles = profiles
        self._careers = careers
        self._notifications = notifications
        self._voice = voice
        self._files = files

    # ------------------------------------------------------------ people

    async def _user(self, user_id: str) -> User:
        user = await self._users.get(user_id)
        if user is None:
            raise not_found("user")
        return user

    async def person(self, user: User, lang: Lang = "en") -> PersonOut:
        studies: str | None = None
        careers: list[str] = []
        place = ", ".join(p for p in (user.place.district, user.place.state) if p) or None
        if user.role == "student":
            profile = await self._profiles.get(user.id)
            if profile is not None:
                s = Studies.from_facts(profile.facts)
                studies, place = s.label(), s.place() or place
            plan = await self._careers.plan(user.id)
            if plan is not None:
                careers = [c.title for c in plan.cards[:5]]
        return PersonOut(
            id=user.id,
            name=user.name or f"User ...{user.phone_last4}",
            role=user.role,
            phone=user.phone,
            lang=user.lang,
            studies=studies,
            place=place,
            careers=careers,
        )

    async def _plan_careers(self, student_id: str) -> list[str]:
        plan = await self._careers.plan(student_id)
        return [c.career_id for c in plan.cards] if plan else []

    @staticmethod
    def _org_out(org: Organisation | None) -> OrganisationOut | None:
        if org is None:
            return None
        return OrganisationOut(id=org.id, name=org.name, kind=org.kind, verified=org.verified)

    async def _mentor_brief(self, mentor: Mentor) -> MentorBrief:
        user = await self._users.get(mentor.id)
        org = await self._mentors.organisation(mentor.organisation_id)
        return MentorBrief(
            id=mentor.id,
            name=user.name if user and user.name else "Mentor",
            phone=user.phone if user else None,
            title=mentor.title,
            organisation=self._org_out(org),
        )

    # ------------------------------------------------------------ cohorts

    async def _cohort_out(
        self,
        cohort: Cohort,
        me: Principal,
        lang: Lang,
        why: list[str] | None = None,
        score: float = 0,
    ) -> CohortOut:
        mentor = await self._mentors.mentor(cohort.mentor_id)
        brief = (
            await self._mentor_brief(mentor)
            if mentor
            else MentorBrief(id=cohort.mentor_id, name="Mentor", phone=None, title="", organisation=None)
        )
        member = await self._mentors.member(cohort.id, me.id)
        titles = await self._careers.titles(cohort.career_ids, lang)
        return CohortOut(
            id=cohort.id,
            name=cohort.name,
            about=cohort.about,
            mentor=brief,
            career_ids=cohort.career_ids,
            career_titles=[titles.get(c, c) for c in cohort.career_ids],
            district=cohort.district,
            languages=cohort.languages,
            open=cohort.open,
            announce_only=cohort.announce_only,
            pinned=cohort.pinned,
            capacity=cohort.capacity,
            members_count=await self._mentors.count_members(cohort.id),
            my_status=member.status if member else None,
            conversation_id=cohort.conversation_id,
            score=round(score, 2),
            why=why or [],
        )

    async def find_cohorts(
        self, me: Principal, career: str | None = None, near: GeoPoint | None = None, lang: Lang = "en"
    ) -> list[CohortOut]:
        """Cohorts ranked for this person. Code scores them, and `why` shows the reasons (no LLM)."""
        user = await self._user(me.id)
        wanted = [career] if career else await self._plan_careers(me.id)
        profile = await self._profiles.get(me.id)
        district = Studies.from_facts(profile.facts).district if profile else None
        titles = await self._careers.titles(wanted, lang)
        scored: list[tuple[float, Cohort, list[str]]] = []
        for cohort in await self._mentors.cohorts():
            why: list[str] = []
            score = 0.0
            shared = [c for c in cohort.career_ids if c in wanted]
            if shared:
                score += 2 * len(shared)
                why.append(WHY["paths"][lang] + ", ".join(titles.get(c, c) for c in shared))
            if district and cohort.district and cohort.district.casefold() == district.casefold():
                score += 1.5
                why.append(WHY["district"][lang].format(district=cohort.district))
            if user.lang in cohort.languages:
                score += 1
                why.append(WHY["speaks_" + user.lang][lang])
            mentor = await self._mentors.mentor(cohort.mentor_id)
            if near is not None and mentor is not None and mentor.point is not None:
                km = km_between(near, mentor.point)
                if km <= 50:
                    score += 1 - km / 50
                    why.append(WHY["km"][lang].format(km=f"{km:.0f}"))
            if career and not shared:
                continue
            if cohort.open:
                why.append(WHY["open"][lang])
            scored.append((score, cohort, why))
        scored.sort(key=lambda x: -x[0])
        return [await self._cohort_out(c, me, lang, why, score) for score, c, why in scored]

    async def cohort(self, me: Principal, cohort_id: str, lang: Lang = "en") -> CohortDetailOut:
        cohort = await self._mentors.cohort(cohort_id)
        if cohort is None:
            raise not_found("cohort")
        base = await self._cohort_out(cohort, me, lang)
        members = []
        for m in await self._mentors.members(cohort.id):
            if m.status == "left":
                continue
            user = await self._users.get(m.student_id)
            if user is not None:
                members.append(
                    MemberOut(person=await self.person(user, lang), status=m.status, since=m.updated_at)
                )
        return CohortDetailOut(**base.model_dump(), members=members)

    async def join(self, me: Principal, cohort_id: str, lang: Lang = "en") -> CohortDetailOut:
        cohort = await self._mentors.cohort(cohort_id)
        if cohort is None:
            raise not_found("cohort")
        current = await self._mentors.member(cohort.id, me.id)
        if current is None or current.status == "left":
            if cohort.open and await self._mentors.count_members(cohort.id) >= cohort.capacity:
                raise ApiError(409, "cohort_full", "This group is full")
            status: MemberStatus = "member" if cohort.open else "requested"
            await self._mentors.set_member(cohort.id, me.id, status)
            if status == "member":
                await self._chats.add_member(cohort.conversation_id, me.id)
            student = await self._user(me.id)
            await self._notify(
                cohort.mentor_id,
                key=f"cohort:{cohort.id}:{me.id}:{status}",
                kind="cohort_join",
                text_key="mentor.joined" if status == "member" else "mentor.join_request",
                values={"name": student.name or "A student", "cohort": cohort.name, "cohort_id": cohort.id},
            )
        return await self.cohort(me, cohort.id, lang)

    async def leave(self, me: Principal, cohort_id: str, lang: Lang = "en") -> CohortDetailOut:
        cohort = await self._mentors.cohort(cohort_id)
        if cohort is None:
            raise not_found("cohort")
        if await self._mentors.member(cohort.id, me.id) is not None:
            await self._mentors.set_member(cohort.id, me.id, "left")
            await self._chats.remove_member(cohort.conversation_id, me.id)
        return await self.cohort(me, cohort.id, lang)

    async def _own_cohort(self, me: Principal, cohort_id: str) -> Cohort:
        cohort = await self._mentors.cohort(cohort_id)
        if cohort is None:
            raise not_found("cohort")
        if cohort.mentor_id != me.id:
            raise ApiError(403, "not_your_cohort", "Only this group's mentor can do this")
        return cohort

    async def create_cohort(self, me: Principal, body: CohortIn, lang: Lang = "en") -> CohortDetailOut:
        if await self._mentors.mentor(me.id) is None:
            raise ApiError(409, "mentor_profile_missing", "Your mentor profile is not set up yet")
        cohort = await new_cohort(self._mentors, self._chats, me.id, body)
        return await self.cohort(me, cohort.id, lang)

    async def update_cohort(
        self, me: Principal, cohort_id: str, body: CohortPatch, lang: Lang = "en"
    ) -> CohortDetailOut:
        await self._own_cohort(me, cohort_id)
        changes: dict[str, Any] = body.model_dump(exclude_unset=True)
        if changes.get("pinned") == "":
            changes["pinned"] = None
        if changes:
            await self._mentors.update_cohort(cohort_id, changes)
        return await self.cohort(me, cohort_id, lang)

    async def decide_member(
        self, me: Principal, cohort_id: str, student_id: str, body: MemberDecisionIn, lang: Lang = "en"
    ) -> CohortDetailOut:
        cohort = await self._own_cohort(me, cohort_id)
        student = await self._user(student_id)
        if student.role != "student":
            raise ApiError(422, "not_a_student", "Only students can be members")
        if body.action == "remove":
            await self._mentors.set_member(cohort.id, student.id, "left")
            await self._chats.remove_member(cohort.conversation_id, student.id)
        else:
            await self._mentors.set_member(cohort.id, student.id, "member")
            await self._chats.add_member(cohort.conversation_id, student.id)
            await self._notify(
                student.id,
                key=f"cohort:{cohort.id}:{student.id}:in",
                kind="cohort_join",
                text_key="mentor.you_are_in",
                values={"cohort": cohort.name, "cohort_id": cohort.id},
            )
        return await self.cohort(me, cohort.id, lang)

    # ------------------------------------------------------------ mentors

    async def mentor(self, me: Principal, mentor_id: str, lang: Lang = "en") -> MentorOut:
        mentor = await self._mentors.mentor(mentor_id)
        if mentor is None:
            raise not_found("mentor")
        brief = await self._mentor_brief(mentor)
        titles = await self._careers.titles(mentor.career_ids, lang)
        cohorts = [
            await self._cohort_out(c, me, lang) for c in await self._mentors.cohorts({"mentor_id": mentor.id})
        ]
        return MentorOut(
            **brief.model_dump(),
            career_ids=mentor.career_ids,
            career_titles=[titles.get(c, c) for c in mentor.career_ids],
            languages=mentor.languages,
            help_offered=mentor.help_offered,
            district=mentor.district,
            state=mentor.state,
            cohorts=cohorts,
        )

    async def my_cohorts(self, me: Principal, lang: Lang = "en") -> list[CohortOut]:
        """A mentor's own cohorts, or the cohorts a student is in or asked to join."""
        if me.role == "mentor":
            cohorts = await self._mentors.cohorts({"mentor_id": me.id})
        else:
            ids = [m.cohort_id for m in await self._mentors.memberships(me.id) if m.status != "left"]
            cohorts = await self._mentors.cohorts({"_id": {"$in": ids}})
        return [await self._cohort_out(c, me, lang) for c in cohorts]

    # ------------------------------------------------------------ conversations

    async def _conversation(self, conversation_id: str) -> Conversation:
        conversation = await self._chats.get(conversation_id)
        if conversation is None:
            raise not_found("conversation")
        return conversation

    async def _conversation_out(
        self, conversation: Conversation, me: Principal, lang: Lang
    ) -> ConversationOut:
        other = None
        pinned = None
        can_post = me.id in conversation.member_ids
        if conversation.kind == "group" and conversation.cohort_id:
            cohort = await self._mentors.cohort(conversation.cohort_id)
            title = cohort.name if cohort else "Group"
            pinned = cohort.pinned if cohort else None
            if cohort is not None and cohort.announce_only and me.id != cohort.mentor_id:
                can_post = False
        else:
            other_id = next((m for m in conversation.member_ids if m != me.id), None)
            other_user = await self._users.get(other_id) if other_id else None
            other = await self.person(other_user, lang) if other_user else None
            title = other.name if other else "Chat"
        return ConversationOut(
            id=conversation.id,
            kind=conversation.kind,
            title=title,
            cohort_id=conversation.cohort_id,
            other=other,
            members_count=len(conversation.member_ids),
            can_post=can_post,
            pinned=pinned,
            last_message_at=conversation.last_message_at,
            last_text=conversation.last_text,
            unread=await self._chats.unread(conversation.id, me.id),
        )

    async def conversations(self, me: Principal, lang: Lang = "en") -> list[ConversationOut]:
        return [await self._conversation_out(c, me, lang) for c in await self._chats.for_member(me.id)]

    async def direct(self, me: Principal, other_id: str, lang: Lang = "en") -> ConversationOut:
        """Open (or reopen) the one-to-one chat between a mentor and a student."""
        other = await self._user(other_id)
        roles = {me.role, other.role}
        if roles != {"mentor", "student"}:
            raise ApiError(422, "direct_needs_mentor_and_student", "One-to-one chats are mentor and student")
        mentor_id, student_id = (me.id, other.id) if me.role == "mentor" else (other.id, me.id)
        conversation = await self._chats.direct(mentor_id, student_id)
        return await self._conversation_out(conversation, me, lang)

    async def _message_out(
        self, message: ChatMessage, me: Principal, lang: Lang, names: dict[str, tuple[str, Role]]
    ) -> MessageOut:
        name, role = names.get(message.sender_id, ("Someone", "student"))
        text = message.texts.get(lang) or message.text
        return MessageOut(
            id=message.id,
            sender=SenderOut(id=message.sender_id, name=name, role=role),
            mine=message.sender_id == me.id,
            text=text,
            original=message.text,
            lang=message.lang,
            translated=message.translated or message.lang == lang,
            has_voice=message.voice_file_id is not None,
            created_at=message.created_at,
        )

    async def messages(
        self, me: Principal, conversation_id: str, after: datetime | None = None, lang: Lang = "en"
    ) -> MessagesOut:
        conversation = await self._conversation(conversation_id)
        now = utcnow()
        messages = await self._chats.messages(conversation.id, after)
        names: dict[str, tuple[str, Role]] = {}
        for sender_id in {m.sender_id for m in messages}:
            user = await self._users.get(sender_id)
            if user is not None:
                names[sender_id] = (user.name or f"User ...{user.phone_last4}", user.role)
        if me.id in conversation.member_ids:
            await self._chats.mark_read(conversation.id, me.id, now)
        return MessagesOut(
            conversation=await self._conversation_out(conversation, me, lang),
            messages=[await self._message_out(m, me, lang, names) for m in messages],
            server_time=now,
        )

    async def _languages(self, conversation: Conversation) -> set[Lang]:
        langs: set[Lang] = set()
        for uid in conversation.member_ids:
            user = await self._users.get(uid)
            if user is not None:
                langs.add(user.lang)
        return langs

    async def _translations(
        self, text: str, source: Lang, targets: set[Lang]
    ) -> tuple[dict[Lang, str], bool]:
        texts: dict[Lang, str] = {source: text}
        ok = True
        for target in sorted(targets - {source}):
            if self._voice is None:
                ok = False
                continue
            try:
                texts[target] = await self._voice.translate_text(text, source, target)
            except (SarvamError, ValueError) as ex:
                log.warning("Chat translation failed: %s", type(ex).__name__)
                ok = False
        return texts, ok

    async def send(
        self,
        me: Principal,
        conversation_id: str,
        *,
        text: str | None = None,
        lang: Lang | None = None,
        audio: bytes | None = None,
        filename: str = "voice.webm",
        content_type: str = "audio/webm",
    ) -> MessageOut:
        conversation = await self._conversation(conversation_id)
        if me.id not in conversation.member_ids:
            raise ApiError(403, "not_a_member", "Join the group first")
        out = await self._conversation_out(conversation, me, "en")
        if not out.can_post:
            raise ApiError(403, "announce_only", "Only the mentor posts in this group")
        sender = await self._user(me.id)
        source = lang or sender.lang
        voice_file_id = None
        if audio is not None:
            if self._files is None:
                raise ApiError(503, "file_storage_off", "Voice notes need FILE_ENCRYPTION_KEY")
            stored = await self._files.save(me.id, "voice_note", filename, content_type, audio)
            voice_file_id = stored.id
            text = ""
            if self._voice is not None:
                try:
                    text = (await self._voice.hear(audio, filename, source)).text
                except (SarvamError, AudioTooLong, ValueError) as ex:
                    log.warning("Voice note not transcribed: %s", type(ex).__name__)
        text = (text or "").strip()
        if not text and voice_file_id is None:
            raise ApiError(422, "empty_message", "Write something or record a voice note")
        texts: dict[Lang, str] = {}
        ok = False
        if text:
            texts, ok = await self._translations(text, source, await self._languages(conversation))
        message = ChatMessage(
            id=new_id(),
            conversation_id=conversation.id,
            sender_id=me.id,
            sender_role=me.role,
            lang=source,
            text=text,
            texts=texts,
            translated=ok,
            voice_file_id=voice_file_id,
        )
        await self._chats.add_message(message)
        await self._chats.mark_read(conversation.id, me.id, message.created_at)
        for uid in await self._alert_readers(conversation, me):
            values: dict[str, str | int] = {
                "name": sender.name or "Someone",
                "conversation_id": conversation.id,
            }
            if out.kind == "group":
                values["chat"] = out.title
            await self._notify(
                uid,
                key=f"chat:{conversation.id}:{uid}:{await self._read_marker(conversation.id, uid)}",
                kind="mentor_reply",
                text_key="mentor.new_message" if out.kind == "group" else "mentor.new_direct_message",
                values=values,
            )
        names = {me.id: (sender.name or f"User ...{sender.phone_last4}", sender.role)}
        return await self._message_out(message, me, source, names)

    async def _alert_readers(self, conversation: Conversation, me: Principal) -> list[str]:
        """Who gets an alert for a new message. A one-to-one chat: the other person. A group: every
        student when the mentor posts, and the mentor when a student posts; students posting to each
        other raise no alert (the chat still shows it as unread)."""
        others = [uid for uid in conversation.member_ids if uid != me.id]
        if conversation.kind != "group":
            return others
        cohort = await self._mentors.cohort(conversation.cohort_id) if conversation.cohort_id else None
        mentor_id = cohort.mentor_id if cohort else None
        if me.id == mentor_id:
            return others
        return [uid for uid in others if uid == mentor_id]

    async def _read_marker(self, conversation_id: str, user_id: str) -> int:
        """One alert per unread stretch: the key changes only after the person reads the chat."""
        last = await self._chats.last_read(conversation_id, user_id)
        return int(last.timestamp()) if last else 0

    async def audio(self, conversation_id: str, message_id: str) -> tuple[bytes, str]:
        message = await self._chats.message(message_id)
        if message is None or message.conversation_id != conversation_id or message.voice_file_id is None:
            raise not_found("voice_note")
        if self._files is None:
            raise ApiError(503, "file_storage_off", "Voice notes need FILE_ENCRYPTION_KEY")
        info, data = await self._files.read(message.sender_id, message.voice_file_id)
        return data, info.content_type

    # ------------------------------------------------------------ openings, endorsements, referrals

    async def _opening_out(self, opening: Opening) -> OpeningOut:
        return OpeningOut(
            id=opening.id,
            title=opening.title,
            kind=opening.kind,
            organisation=self._org_out(await self._mentors.organisation(opening.organisation_id)),
            about=opening.about,
            district=opening.district,
            career_ids=opening.career_ids,
            skills=opening.skills,
            link=opening.link,
            open_until=opening.open_until,
        )

    async def openings(self, me: Principal, career: str | None = None) -> list[OpeningOut]:
        wanted = [career] if career else (await self._plan_careers(me.id) if me.role == "student" else [])
        found = await self._mentors.openings(wanted or None)
        if not found and wanted:
            found = await self._mentors.openings()
        return [await self._opening_out(o) for o in found]

    async def _endorsement_out(self, e: Endorsement) -> EndorsementOut:
        user = await self._users.get(e.mentor_id)
        mentor = await self._mentors.mentor(e.mentor_id)
        org = await self._mentors.organisation(mentor.organisation_id) if mentor else None
        return EndorsementOut(
            id=e.id,
            skill=e.skill,
            note=e.note,
            mentor_name=user.name if user and user.name else "Mentor",
            organisation=org.name if org else None,
            created_at=e.created_at,
        )

    async def endorsements(self, student_id: str) -> list[EndorsementOut]:
        return [await self._endorsement_out(e) for e in await self._mentors.endorsements(student_id)]

    async def endorse(self, me: Principal, body: EndorsementIn) -> EndorsementOut:
        student = await self._user(body.student_id)
        if student.role != "student":
            raise ApiError(422, "not_a_student", "Only students can be endorsed")
        e = await self._mentors.endorse(me.id, student.id, body.skill.strip(), body.note.strip())
        mentor = await self._user(me.id)
        await self._notify(
            student.id,
            key=f"endorse:{e.id}",
            kind="endorsement",
            text_key="mentor.endorsed",
            values={"name": mentor.name or "Your mentor", "skill": e.skill},
        )
        return await self._endorsement_out(e)

    async def _referral_out(self, r: Referral, lang: Lang) -> ReferralOut:
        opening = await self._mentors.opening(r.opening_id) if r.opening_id else None
        employer_job = (
            await self._jobs.get(r.employer_job_id) if r.employer_job_id and self._jobs is not None else None
        )
        job = (
            job_from_opening(opening, await self._mentors.organisation(opening.organisation_id))
            if opening
            else job_from_employer(employer_job)
            if employer_job
            else None
        )
        student = await self._users.get(r.student_id)
        mentor = await self._users.get(r.mentor_id)
        return ReferralOut(
            id=r.id,
            opening=await self._opening_out(opening) if opening else None,
            job=job,
            student=await self.person(student, lang) if student else None,
            mentor_name=mentor.name if mentor and mentor.name else "Mentor",
            note=r.note,
            status=r.status,
            created_at=r.created_at,
        )

    async def refer(self, me: Principal, body: ReferralIn, lang: Lang = "en") -> ReferralOut:
        """Refer a mentee to one job. Referring the same mentee to the same job again returns the first."""
        student = await self._user(body.student_id)
        if student.role != "student":
            raise ApiError(422, "not_a_student", "Only students can be referred")
        if not await self._can_refer(me.id, student.id):
            raise ApiError(403, "not_your_mentee", "Refer students in your groups or one-to-one chats only")
        if body.opening_id is not None:
            opening = await self._mentors.opening(body.opening_id)
            if opening is None:
                raise not_found("opening")
            title = opening.title
        else:
            employer_job = await self._jobs.get(body.employer_job_id or "") if self._jobs else None
            if employer_job is None or employer_job.status != "published":
                raise not_found("employer_job")
            title = job_from_employer(employer_job).title
        same = await self._mentors.same_referral(me.id, student.id, body.opening_id, body.employer_job_id)
        if same is not None:
            return await self._referral_out(same, lang)
        r = await self._mentors.insert_referral(
            Referral(
                id=new_id(),
                mentor_id=me.id,
                student_id=student.id,
                opening_id=body.opening_id,
                employer_job_id=body.employer_job_id,
                note=body.note,
            )
        )
        await self._notify(
            student.id,
            key=f"referral:{r.id}",
            kind="referral",
            text_key="mentor.referred",
            values={"opening": title},
        )
        return await self._referral_out(r, lang)

    async def _can_refer(self, mentor_id: str, student_id: str) -> bool:
        """A mentee: a member of one of the mentor's groups, or in a one-to-one chat with them."""
        return await self._mentors.is_mentee(mentor_id, student_id) or await self._chats.has_direct(
            mentor_id, student_id
        )

    async def mentees(self, me: Principal, lang: Lang = "en") -> list[MenteeOut]:
        """The students under the mentor, with where each one stands: group members (in the order they
        joined), then students only in a one-to-one chat. Counts are worked out in code."""
        groups: dict[str, list[str]] = {}
        joined: dict[str, datetime] = {}
        for cohort in await self._mentors.cohorts({"mentor_id": me.id}):
            for m in await self._mentors.members(cohort.id, "member"):
                groups.setdefault(m.student_id, []).append(cohort.name)
                if m.student_id not in joined or m.created_at < joined[m.student_id]:
                    joined[m.student_id] = m.created_at
        ids = sorted(groups, key=lambda i: joined[i])
        ids += [i for i in await self._chats.direct_students(me.id) if i not in groups]
        users = {u.id: u for u in await self._users.many(ids)}
        referred: dict[str, int] = {}
        for r in await self._mentors.referrals(mentor_id=me.id):
            referred[r.student_id] = referred.get(r.student_id, 0) + 1
        tasks = await self._missions.tasks_of_many(ids) if self._missions is not None and ids else []
        out = []
        for student_id in ids:
            user = users.get(student_id)
            if user is None or user.role != "student":
                continue
            person = await self.person(user, lang)
            profile = await self._profiles.get(user.id)
            mine = [t for t in tasks if t.student_id == user.id]
            vouched = [e for e in await self._mentors.endorsements(user.id) if e.mentor_id == me.id]
            out.append(
                MenteeOut(
                    id=user.id,
                    name=person.name,
                    phone=person.phone,
                    lang=user.lang,
                    studies=person.studies,
                    place=person.place,
                    careers=person.careers[:3],
                    via="group" if user.id in groups else "chat",
                    cohorts=groups.get(user.id, []),
                    joined_at=joined.get(user.id),
                    has_card=bool(profile and profile.card),
                    proofs=sum(t.status == "approved" for t in mine),
                    to_sign=sum(t.status == "submitted" and t.mentor_id == me.id for t in mine),
                    referrals=referred.get(user.id, 0),
                    vouched=len(vouched),
                )
            )
        return out

    async def jobs(self, me: Principal) -> list[JobOut]:
        """Every job the mentor can refer to: organisations' openings and employers' published vacancies
        from WhatsApp. Jobs on the mentor's paths and in their district first; each lists the mentor's
        mentees already referred to it."""
        mentor = await self._mentors.mentor(me.id)
        paths = set(mentor.career_ids) if mentor else set()
        district = (mentor.district or "").strip().lower() if mentor else ""
        referred: dict[tuple[str, str], list[str]] = {}
        for r in await self._mentors.referrals(mentor_id=me.id):
            key = ("opening", r.opening_id) if r.opening_id else ("employer_job", r.employer_job_id or "")
            referred.setdefault(key, []).append(r.student_id)
        found: list[JobOut] = []
        openings = await self._mentors.openings()
        orgs = await self._mentors.organisations(sorted({o.organisation_id for o in openings}))
        found += [job_from_opening(o, orgs.get(o.organisation_id)) for o in openings]
        if self._jobs is not None:
            found += [job_from_employer(j) for j in await self._jobs.list_jobs({"status": "published"})]
        for job in found:
            job.fits_your_paths = bool(paths & set(job.career_ids))
            job.near_you = bool(district) and district in (job.place or "").lower()
            job.referred = referred.get((job.source, job.id), [])
        found.sort(key=lambda j: (not j.fits_your_paths, not j.near_you, j.title))
        return found

    async def referrals(self, me: Principal, lang: Lang = "en") -> list[ReferralOut]:
        found = (
            await self._mentors.referrals(mentor_id=me.id)
            if me.role == "mentor"
            else await self._mentors.referrals(student_id=me.id)
        )
        return [await self._referral_out(r, lang) for r in found]

    async def set_referral(
        self, me: Principal, referral_id: str, body: ReferralStatusIn, lang: Lang = "en"
    ) -> ReferralOut:
        r = await self._mentors.referral(referral_id)
        if r is None:
            raise not_found("referral")
        if me.id not in (r.mentor_id, r.student_id):
            raise ApiError(403, "not_your_referral", "Only the mentor or the student can update this")
        updated = await self._mentors.set_referral_status(r.id, body.status)
        assert updated is not None
        return await self._referral_out(updated, lang)

    async def student_page(
        self, me: Principal, student_id: str, profile_out: ProfileOut | None, lang: Lang = "en"
    ) -> StudentPageOut:
        student = await self._user(student_id)
        if student.role != "student":
            raise not_found("student")
        cohorts_ids = [m.cohort_id for m in await self._mentors.memberships(student.id) if m.status != "left"]
        cohorts = await self._mentors.cohorts({"_id": {"$in": cohorts_ids}})
        refs = [r for r in await self._mentors.referrals(student_id=student.id)]
        return StudentPageOut(
            person=await self.person(student, lang),
            profile=profile_out,
            cohorts=[await self._cohort_out(c, me, lang) for c in cohorts],
            endorsements=await self.endorsements(student.id),
            referrals=[await self._referral_out(r, lang) for r in refs],
        )

    async def forget(self, student_id: str) -> None:
        """Part of deleting a profile: memberships, direct chats, messages, endorsements, referrals."""
        for m in await self._mentors.memberships(student_id):
            cohort = await self._mentors.cohort(m.cohort_id)
            if cohort is not None:
                await self._chats.remove_member(cohort.conversation_id, student_id)
        await self._chats.delete_member_data(student_id)
        await self._mentors.delete_student(student_id)

    # ------------------------------------------------------------ notifications

    async def _notify(
        self, user_id: str, *, key: str, kind: str, text_key: str, values: dict[str, str | int]
    ) -> None:
        if self._notifications is None:
            return
        try:
            await self._notifications.notify(
                key=key, kind=kind, channel="in_app", text_key=text_key, values=values, user_id=user_id
            )
        except Exception as ex:  # an alert must never break the chat
            log.warning("Mentor notification not stored: %s", type(ex).__name__)


PERIOD_WORDS = {"hour": "an hour", "day": "a day", "week": "a week", "month": "a month", "task": "a task"}


def job_from_opening(opening: Opening, org: Organisation | None) -> JobOut:
    return JobOut(
        source="opening",
        id=opening.id,
        title=opening.title,
        employer=org.name if org else None,
        kind=opening.kind,
        place=", ".join(p for p in (opening.district, opening.state) if p) or None,
        about=opening.about,
        career_ids=opening.career_ids,
        skills=opening.skills,
        link=opening.link,
        open_until=opening.open_until,
    )


def job_from_employer(job: EmployerJob) -> JobOut:
    """An employer's vacancy from a WhatsApp voice note, published by the employer (never a contact)."""
    d = job.details
    pay = f"₹{d.pay:,} {PERIOD_WORDS.get(d.period or '', '')}".strip() if d.pay else None
    about = ", ".join(x for x in (d.days, d.hours) if x)
    return JobOut(
        source="employer_job",
        id=job.id,
        title=d.role or "Local job",
        employer=d.shop,
        kind=d.period or "job",
        place=d.village,
        about=about,
        pay=pay,
        openings=d.openings,
    )


async def new_cohort(
    mentors: MentorRepository, chats: ConversationRepository, mentor_id: str, body: CohortIn
) -> Cohort:
    """A cohort and its group chat (the mentor is the chat's first member). Also used by the seed."""
    cohort_id = new_id()
    conversation = await chats.insert(
        Conversation(id=new_id(), kind="group", cohort_id=cohort_id, member_ids=[mentor_id])
    )
    cohort = Cohort(id=cohort_id, mentor_id=mentor_id, conversation_id=conversation.id, **body.model_dump())
    return await mentors.insert_cohort(cohort)


def make_mentor_service(
    db: Db, voice: VoiceService | None = None, files: FileService | None = None
) -> MentorService:
    return MentorService(
        MentorRepository(db),
        ConversationRepository(db),
        UserRepository(db),
        ProfileRepository(db),
        CareerRepository(db),
        make_notification_service(db),
        voice,
        files,
        EmployerJobRepository(db),
        MissionRepository(db),
    )
