"""Endpoints: GET /wallet, POST /wallet/payout"""
from fastapi import APIRouter

from app.core.deps import DbDep, ProvidersDep, UserDep
from app.schemas.work import PayoutIn, WalletEntryOut, WalletOut
from app.services import wallet

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletOut)
def get_wallet(user: UserDep, db: DbDep) -> WalletOut:
    return wallet.summary(db, user)


@router.post("/payout", response_model=WalletEntryOut)
def payout(body: PayoutIn, user: UserDep, db: DbDep, providers: ProvidersDep) -> WalletEntryOut:
    entry = wallet.request_payout(db, providers, user, body.amount_inr)
    db.commit()
    return WalletEntryOut.model_validate(entry)
