"""Endpoints: POST /auth/otp, POST /auth/verify, GET/PATCH /auth/me"""
from fastapi import APIRouter

from app.core.deps import DbDep, ProvidersDep, SettingsDep, UserDep
from app.core.errors import AppError, not_found, unavailable
from app.core.security import create_access_token, normalize_phone
from app.models import School
from app.schemas.core import OtpRequest, OtpSent, TokenOut, UserOut, UserUpdate, VerifyRequest
from app.services import audit
from app.services.otp import OtpError
from app.services.users import create_user, find_by_phone

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/otp", response_model=OtpSent)
def send_otp(body: OtpRequest, providers: ProvidersDep) -> OtpSent:
    phone = normalize_phone(body.phone)
    try:
        providers.otp.send(phone)
    except OtpError as exc:
        raise unavailable(str(exc)) from exc
    return OtpSent(provider=providers.otp.name)


@router.post("/verify", response_model=TokenOut)
def verify(body: VerifyRequest, db: DbDep, settings: SettingsDep, providers: ProvidersDep) -> TokenOut:
    phone = normalize_phone(body.phone)
    try:
        ok = providers.otp.verify(phone, body.code)
    except OtpError as exc:
        raise unavailable(str(exc)) from exc
    if not ok:
        raise AppError(401, "invalid_code", "Wrong or expired code")
    user = find_by_phone(db, phone, settings)
    is_new = user is None
    if is_new and not body.create:
        raise AppError(404, "no_account", "No account for this phone. Ask your district admin to create one.")
    if is_new:
        if body.school_id and db.get(School, body.school_id) is None:
            raise not_found("School")
        user = create_user(db, settings, phone=phone, role=body.role, name=body.name, lang=body.lang,
                           district=body.district, dob=body.dob, school_id=body.school_id)
    audit.record(db, user.id, "auth.login", str(user.id), new=is_new)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, user.role, settings), user=UserOut.model_validate(user),
                    is_new=is_new)


@router.get("/me", response_model=UserOut)
def me(user: UserDep) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut)
def update_me(body: UserUpdate, user: UserDep, db: DbDep) -> UserOut:
    changes = body.model_dump(exclude_unset=True)
    if changes.get("school_id") and db.get(School, changes["school_id"]) is None:
        raise not_found("School")
    for key, value in changes.items():
        setattr(user, key, value)
    db.commit()
    return UserOut.model_validate(user)
