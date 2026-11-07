"""Endpoints: GET/POST /listings, GET /listings/{id}, GET /listings/{id}/applications, POST /applications,
GET /me/applications"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.deps import DbDep, PartnerDep, StudentDep, UserDep, require_capability
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.roles import Cap, Role
from app.models import Application, Listing, Profile, Scheme, User
from app.schemas.work import ApplicationIn, ApplicationOut, ListingForStudent, ListingIn, ListingOut
from app.services import audit, rules

router = APIRouter(tags=["listings"])


def _for_student(listing: Listing, facts: dict) -> ListingForStudent:
    out = ListingForStudent.model_validate(listing)
    if listing.rule:
        result = rules.evaluate_rule(listing.rule, facts)
        out.eligibility, out.ask_fact = result.eligibility, result.ask_fact
    return out


@router.get("/listings", response_model=list[ListingForStudent])
def list_listings(user: UserDep, db: DbDep, district: str | None = None, type: str | None = None) -> list[ListingForStudent]:
    query = select(Listing).where(Listing.status == "open").order_by(Listing.created_at.desc())
    district = district or (user.district if user.role == Role.STUDENT else None)
    if district:
        query = query.where(Listing.district == district)
    if type:
        query = query.where(Listing.type == type)
    profile = db.get(Profile, user.id) if user.role == Role.STUDENT else None
    facts = (profile.facts or {}) if profile else {}
    return [_for_student(l, facts) for l in db.scalars(query)]


@router.post("/listings", response_model=ListingOut, status_code=201)
def create_listing(body: ListingIn, db: DbDep, user: User = Depends(require_capability(Cap.POST_LISTINGS))) -> ListingOut:
    if body.rule is not None:
        try:
            rules.validate_rule(body.rule)
        except rules.RuleError as exc:
            raise bad_request("invalid_rule", str(exc)) from exc
    listing = Listing(partner_id=user.id, **body.model_dump())
    db.add(listing)
    audit.record(db, user.id, "listing.create", str(listing.id))
    db.commit()
    return ListingOut.model_validate(listing)


@router.get("/listings/{listing_id}", response_model=ListingOut)
def get_listing(listing_id: uuid.UUID, user: UserDep, db: DbDep) -> ListingOut:
    listing = db.get(Listing, listing_id)
    if listing is None:
        raise not_found("Listing")
    return ListingOut.model_validate(listing)


@router.get("/listings/{listing_id}/applications", response_model=list[ApplicationOut])
def listing_applications(listing_id: uuid.UUID, user: PartnerDep, db: DbDep) -> list[ApplicationOut]:
    listing = db.get(Listing, listing_id)
    if listing is None:
        raise not_found("Listing")
    if user.role != Role.ADMIN and listing.partner_id != user.id:
        raise forbidden("Only the listing owner can see applications")
    rows = db.scalars(select(Application).where(Application.target_type == "listing",
                                                Application.target_id == str(listing.id)))
    return [ApplicationOut.model_validate(a) for a in rows]


@router.post("/applications", response_model=ApplicationOut, status_code=201)
def apply(body: ApplicationIn, user: StudentDep, db: DbDep) -> ApplicationOut:
    if body.target_type == "listing":
        try:
            listing = db.get(Listing, uuid.UUID(body.target_id))
        except ValueError:
            listing = None
        if listing is None or listing.status != "open":
            raise not_found("Listing")
    elif db.get(Scheme, body.target_id) is None:
        raise not_found("Scheme")
    application = Application(user_id=user.id, target_type=body.target_type, target_id=body.target_id)
    db.add(application)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("already_applied", "You have already applied") from exc
    return ApplicationOut.model_validate(application)


@router.get("/me/applications", response_model=list[ApplicationOut])
def my_applications(user: StudentDep, db: DbDep) -> list[ApplicationOut]:
    rows = db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.created_at.desc()))
    return [ApplicationOut.model_validate(a) for a in rows]
