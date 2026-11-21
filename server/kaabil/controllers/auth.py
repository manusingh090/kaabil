from typing import Annotated

from fastapi import APIRouter, Depends

from kaabil.controllers.deps import Auth, Me, Users, require
from kaabil.core.http import ERRORS, roles
from kaabil.dto.auth import (
    ConsentIn,
    JoinClassIn,
    OtpRequest,
    OtpSent,
    TokenOut,
    UserOut,
    UserUpdate,
    VerifyRequest,
)
from kaabil.services.auth_service import Principal

router = APIRouter(tags=["login"], responses=ERRORS)


ANYONE = roles("student", "teacher", "partner", "mentor", "admin")
OTP_TTL_S = 300


@router.post("/auth/otp", response_model=OtpSent, openapi_extra=roles("public"))
async def send_otp(body: OtpRequest) -> OtpSent:
    """Ask for a login code. While prototyping nothing is sent: the code is fixed (DEV_OTP)."""
    return OtpSent(expires_in_s=OTP_TTL_S, resend_after_s=0)


@router.post("/auth/verify", response_model=TokenOut, openapi_extra=roles("public"))
async def verify_otp(body: VerifyRequest, auth: Auth, users: Users) -> TokenOut:
    """Check the code and return a token. A phone with an account keeps its role; a new phone is a student."""
    user, is_new = await auth.verify(body.phone, body.code, body.lang)
    token, expires_at = auth.issue_token(user)
    return TokenOut(access_token=token, expires_at=expires_at, user=await users.out(user), is_new=is_new)


@router.get("/me", response_model=UserOut, openapi_extra=ANYONE)
async def get_me(me: Me, users: Users) -> UserOut:
    return await users.get(me.id)


@router.patch("/me", response_model=UserOut, openapi_extra=ANYONE)
async def update_me(body: UserUpdate, me: Me, users: Users) -> UserOut:
    return await users.update(me.id, body)


@router.post("/me/consent", response_model=UserOut, openapi_extra=roles("student"))
async def give_consent(
    body: ConsentIn, me: Annotated[Principal, Depends(require("student"))], users: Users
) -> UserOut:
    """Record consent. `sensitive_facts` is asked before Find money asks about income or category."""
    return await users.consent(me.id, body)


@router.post("/me/class", response_model=UserOut, openapi_extra=roles("student"))
async def join_class(
    body: JoinClassIn, me: Annotated[Principal, Depends(require("student"))], users: Users
) -> UserOut:
    """Join a teacher's class with its code (or move to another class). The teacher then verifies the
    profile; a profile already waiting for a check shows up for the new teacher."""
    return await users.join_class(me.id, body)
