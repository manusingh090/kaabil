from fastapi import APIRouter

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.auth import (
    ConsentIn,
    JoinClassIn,
    OtpRequest,
    OtpSent,
    TokenOut,
    UserOut,
    UserUpdate,
    VerifyRequest,
)

router = APIRouter(tags=["login"], responses=ERRORS)


@router.post("/auth/otp", response_model=OtpSent, openapi_extra=roles("public"))
def send_otp(body: OtpRequest) -> OtpSent:
    """Send a login code by SMS."""
    not_built()


@router.post("/auth/verify", response_model=TokenOut, openapi_extra=roles("public"))
def verify_otp(body: VerifyRequest) -> TokenOut:
    """Check the code and return a token. A new phone becomes a student or teacher account."""
    not_built()


@router.get(
    "/me",
    response_model=UserOut,
    dependencies=AUTH,
    openapi_extra=roles("student", "teacher", "partner", "mentor", "admin"),
)
def get_me() -> UserOut:
    not_built()


@router.patch(
    "/me",
    response_model=UserOut,
    dependencies=AUTH,
    openapi_extra=roles("student", "teacher", "partner", "mentor", "admin"),
)
def update_me(body: UserUpdate) -> UserOut:
    not_built()


@router.post("/me/consent", response_model=UserOut, dependencies=AUTH, openapi_extra=roles("student"))
def give_consent(body: ConsentIn) -> UserOut:
    """Record consent. `sensitive_facts` is asked before Find money asks about income or category."""
    not_built()


@router.post("/me/class", response_model=UserOut, dependencies=AUTH, openapi_extra=roles("student"))
def join_class(body: JoinClassIn) -> UserOut:
    """Join a teacher's class with its code. The teacher then verifies the profile and signs missions."""
    not_built()
