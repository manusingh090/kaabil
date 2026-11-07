"""Endpoints: POST /credentials/issue, GET /credentials/verify/{id}, POST /credentials/verify, GET /me/credentials,
GET /credentials/issuer"""
import uuid

from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import DbDep, ProvidersDep, SettingsDep, TeacherDep, UserDep
from app.core.errors import forbidden, not_found
from app.models import Credential, User
from app.schemas.work import CredentialOut, IssueIn, IssuerOut, VerifyIn, VerifyOut
from app.services import missions
from app.services.classes import can_act_for_student

router = APIRouter(tags=["credentials"])


@router.post("/credentials/issue", response_model=CredentialOut, status_code=201)
def issue(body: IssueIn, user: TeacherDep, db: DbDep, providers: ProvidersDep, settings: SettingsDep) -> CredentialOut:
    student = db.get(User, body.user_id)
    if student is None:
        raise not_found("Student")
    if not can_act_for_student(db, user, student.id):
        raise forbidden("You can issue credentials only to your own students")
    credential = missions.issue_credential(db, providers, student=student, skill_id=body.skill_id,
                                           evidence={"type": "TeacherObservation", **body.evidence}, issued_by=user)
    db.commit()
    return missions.credential_out(credential, settings)


@router.get("/credentials/issuer", response_model=IssuerOut)
def issuer(providers: ProvidersDep) -> IssuerOut:
    return IssuerOut(issuer=providers.signer.issuer, public_key=providers.signer.public_key_b64)


@router.get("/credentials/verify/{credential_id}", response_model=VerifyOut)
def verify_stored(credential_id: uuid.UUID, db: DbDep, providers: ProvidersDep) -> VerifyOut:
    """Public: what the QR code links to."""
    credential = db.get(Credential, credential_id)
    signer = providers.signer
    if credential is None:
        return VerifyOut(valid=False, issuer=signer.issuer, public_key=signer.public_key_b64, reason="unknown credential")
    valid = signer.verify(credential.vc, credential.signature)
    return VerifyOut(valid=valid, credential_id=credential.id, issuer=signer.issuer, public_key=signer.public_key_b64,
                     reason="signature valid" if valid else "signature does not match")


@router.post("/credentials/verify", response_model=VerifyOut)
def verify_presented(body: VerifyIn, providers: ProvidersDep) -> VerifyOut:
    """Public: verify a credential exactly as presented (any changed character makes it invalid)."""
    signer = providers.signer
    valid = signer.verify(body.vc, body.signature)
    cred_id = None
    try:
        cred_id = uuid.UUID(str(body.vc.get("id", "")).removeprefix("urn:uuid:"))
    except ValueError:
        pass
    return VerifyOut(valid=valid, credential_id=cred_id, issuer=signer.issuer, public_key=signer.public_key_b64,
                     reason="signature valid" if valid else "signature does not match")


@router.get("/me/credentials", response_model=list[CredentialOut])
def my_credentials(user: UserDep, db: DbDep, settings: SettingsDep) -> list[CredentialOut]:
    rows = db.scalars(select(Credential).where(Credential.user_id == user.id).order_by(Credential.issued_at.desc()))
    return [missions.credential_out(c, settings) for c in rows]
