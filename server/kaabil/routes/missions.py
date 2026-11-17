from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.missions import (
    AttemptOut,
    CredentialCheckOut,
    CredentialOut,
    MissionIn,
    MissionOut,
    SignIn,
    WalletOut,
)

router = APIRouter(tags=["missions"], responses=ERRORS)


@router.get(
    "/missions", response_model=list[MissionOut], dependencies=AUTH, openapi_extra=roles("student", "teacher")
)
def list_missions(lat: float | None = None, lon: float | None = None) -> list[MissionOut]:
    """Open missions, nearest first when a location is given."""
    not_built()


@router.get(
    "/missions/{mission_id}",
    response_model=MissionOut,
    dependencies=AUTH,
    openapi_extra=roles("student", "teacher", "partner", "admin"),
)
def get_mission(mission_id: str) -> MissionOut:
    not_built()


@router.post(
    "/missions",
    response_model=MissionOut,
    status_code=201,
    dependencies=AUTH,
    openapi_extra=roles("teacher", "partner", "admin"),
)
def post_mission(body: MissionIn) -> MissionOut:
    not_built()


@router.post(
    "/missions/{mission_id}/attempts",
    response_model=AttemptOut,
    status_code=201,
    dependencies=AUTH,
    openapi_extra=roles("student"),
)
def submit_attempt(
    mission_id: str,
    meta: Annotated[
        str, Form(description="JSON of AttemptForm: client_id, photos_meta (same order as photos), note")
    ],
    photos: Annotated[list[UploadFile], File(description="1 to 5 photos")],
) -> AttemptOut:
    """Submit proof. The Proof Checker advises; the teacher signs before any credential or pay."""
    not_built()


@router.get(
    "/me/attempts", response_model=list[AttemptOut], dependencies=AUTH, openapi_extra=roles("student")
)
def my_attempts() -> list[AttemptOut]:
    not_built()


@router.post(
    "/attempts/{attempt_id}/sign",
    response_model=AttemptOut,
    dependencies=AUTH,
    openapi_extra=roles("teacher"),
)
def sign_attempt(attempt_id: str, body: SignIn) -> AttemptOut:
    """The student's teacher approves (credential + ₹70 to the student, ₹10 to the teacher) or sends back."""
    not_built()


@router.get(
    "/me/credentials", response_model=list[CredentialOut], dependencies=AUTH, openapi_extra=roles("student")
)
def my_credentials() -> list[CredentialOut]:
    not_built()


@router.get(
    "/credentials/{credential_id}/verify", response_model=CredentialCheckOut, openapi_extra=roles("public")
)
def verify_credential(credential_id: str) -> CredentialCheckOut:
    """Anyone (an employer, say) can check a Proof of Skill."""
    not_built()


@router.get(
    "/me/wallet", response_model=WalletOut, dependencies=AUTH, openapi_extra=roles("student", "teacher")
)
def my_wallet() -> WalletOut:
    not_built()
