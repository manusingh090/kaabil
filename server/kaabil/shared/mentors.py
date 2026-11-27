"""Mentors and cohorts (PLAN_NEXT 4.4): the small types every layer shares."""

from __future__ import annotations

from typing import Literal

from kaabil.shared.common import Lang

OrganisationKind = Literal["ngo", "company", "csr"]
OpeningKind = Literal["job", "internship", "task"]

MemberStatus = Literal["requested", "member", "left"]
"""requested: waits for the mentor (closed cohort); member: in the group; left: left or removed."""

ConversationKind = Literal["group", "direct"]
"""group: one per cohort, the mentor and all members; direct: one mentor and one student."""

ReferralStatus = Literal["sent", "seen", "applied", "selected", "not_selected"]


def hindi() -> list[Lang]:
    """Default language list for mentors and cohorts."""
    return ["hi"]
