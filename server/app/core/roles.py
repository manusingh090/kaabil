from datetime import date
from enum import StrEnum


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    MENTOR = "mentor"
    PARTNER = "partner"
    ADMIN = "admin"


# Mentors are created by teacher invite; partners and admins by an admin or the seed script.
SELF_SIGNUP_ROLES = frozenset({Role.STUDENT, Role.TEACHER})


class PartnerType(StrEnum):
    """What kind of organisation a partner account is. Decides what it may do (CAPABILITIES)."""

    PANCHAYAT = "panchayat"  # gram panchayat / local body: local paid village tasks
    NGO = "ngo"  # outreach, entitlements, community programmes
    EMPLOYER = "employer"  # hiring: apprenticeships, internships, jobs (incl. CSR)


class Cap(StrEnum):
    """Capabilities. The server enforces them (require_capability) and the portal builds its menu from them."""

    POST_MISSIONS = "post_missions"
    MISSION_TEMPLATES = "mission_templates"
    POST_LISTINGS = "post_listings"
    SCHEME_CHECKER = "scheme_checker"
    OUTREACH_CAMP = "outreach_camp"
    TALENT_POOL = "talent_pool"
    VERIFY_CREDENTIALS = "verify_credentials"
    CATALOG = "catalog"
    SUGGEST_FIX = "suggest_fix"
    DISTRICT_STATS = "district_stats"
    REVIEW_CHANGES = "review_changes"
    ADMIN_TOOLS = "admin_tools"


_PARTNER_BASE = {Cap.VERIFY_CREDENTIALS, Cap.CATALOG, Cap.SUGGEST_FIX}
PARTNER_CAPABILITIES: dict[str | None, frozenset[Cap]] = {
    PartnerType.PANCHAYAT: frozenset(_PARTNER_BASE | {Cap.POST_MISSIONS, Cap.MISSION_TEMPLATES, Cap.SCHEME_CHECKER}),
    PartnerType.NGO: frozenset(_PARTNER_BASE | {Cap.POST_MISSIONS, Cap.MISSION_TEMPLATES, Cap.POST_LISTINGS,
                                                Cap.SCHEME_CHECKER, Cap.OUTREACH_CAMP}),
    PartnerType.EMPLOYER: frozenset(_PARTNER_BASE | {Cap.POST_LISTINGS, Cap.TALENT_POOL}),
    # Legacy partner rows without a type keep the union of partner capabilities.
    None: frozenset(_PARTNER_BASE | {Cap.POST_MISSIONS, Cap.MISSION_TEMPLATES, Cap.POST_LISTINGS, Cap.SCHEME_CHECKER}),
}
ROLE_CAPABILITIES: dict[str, frozenset[Cap]] = {
    Role.ADMIN: frozenset(Cap),
    Role.TEACHER: frozenset({Cap.POST_MISSIONS, Cap.MISSION_TEMPLATES, Cap.SUGGEST_FIX, Cap.SCHEME_CHECKER,
                             Cap.VERIFY_CREDENTIALS, Cap.CATALOG}),
    Role.STUDENT: frozenset({Cap.VERIFY_CREDENTIALS, Cap.CATALOG}),
    Role.MENTOR: frozenset({Cap.VERIFY_CREDENTIALS, Cap.CATALOG}),
}


def capabilities_for(role: str, partner_type: str | None) -> frozenset[Cap]:
    if role == Role.PARTNER:
        return PARTNER_CAPABILITIES.get(partner_type, PARTNER_CAPABILITIES[None])
    return ROLE_CAPABILITIES.get(role, frozenset())


def age_on(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def is_minor(dob: date | None, today: date | None = None) -> bool:
    """Unknown age counts as a minor: payouts are the risky direction."""
    if dob is None:
        return True
    return age_on(dob, today or date.today()) < 18
