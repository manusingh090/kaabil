"""Wallet ledger. Minors earn learning credits; adults earn money that is paid out through the payout provider.

Ledger kinds: credit (+, minors, not withdrawable), earning (+, withdrawable), payout (-, money sent out).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, bad_request, forbidden
from app.core.roles import is_minor
from app.models import User, WalletEntry
from app.providers import Providers
from app.schemas.work import WalletEntryOut, WalletOut
from app.services import audit
from app.services.payments import PaymentError


def _sum(entries: list[WalletEntry], kind: str) -> int:
    return sum(e.amount_inr for e in entries if e.kind == kind)


def summary(db: Session, user: User) -> WalletOut:
    entries = list(db.scalars(select(WalletEntry).where(WalletEntry.user_id == user.id).order_by(WalletEntry.created_at.desc())))
    earnings, paid_out = _sum(entries, "earning"), -_sum(entries, "payout")
    return WalletOut(
        is_minor=is_minor(user.dob), credits_inr=_sum(entries, "credit"), earnings_inr=earnings, paid_out_inr=paid_out,
        payable_inr=max(earnings - paid_out, 0), entries=[WalletEntryOut.model_validate(e) for e in entries],
    )


def _payout(db: Session, providers: Providers, user: User, amount: int, ref: str) -> WalletEntry:
    try:
        result = providers.payouts.payout(user.id, amount, ref)
    except PaymentError as exc:
        raise AppError(503, "payout_unavailable", str(exc)) from exc
    entry = WalletEntry(user_id=user.id, amount_inr=-amount, kind="payout", ref=ref, provider=providers.payouts.name,
                        detail=result, note="Paid out")
    db.add(entry)
    audit.record(db, user.id, "wallet.payout", ref, amount_inr=amount, provider=providers.payouts.name)
    return entry


def pay_for_mission(db: Session, providers: Providers, user: User, amount: int, ref: str) -> WalletEntry | None:
    """Minor: learning credits. Adult: earning, then an immediate payout attempt (earning stays payable if it fails)."""
    if amount <= 0:
        return None
    if is_minor(user.dob):
        entry = WalletEntry(user_id=user.id, amount_inr=amount, kind="credit", ref=ref, provider="credit",
                            note="Learning credits (under 18)")
        db.add(entry)
        db.flush()
        return entry
    earning = WalletEntry(user_id=user.id, amount_inr=amount, kind="earning", ref=ref, provider="credit", note="Mission pay")
    db.add(earning)
    db.flush()
    try:
        entry = _payout(db, providers, user, amount, ref)
        db.flush()
        return entry
    except AppError:
        return earning


def credit_earning(db: Session, user: User, amount: int, ref: str, note: str) -> WalletEntry:
    entry = WalletEntry(user_id=user.id, amount_inr=amount, kind="earning", ref=ref, provider="credit", note=note)
    db.add(entry)
    db.flush()
    return entry


def request_payout(db: Session, providers: Providers, user: User, amount: int) -> WalletEntry:
    if is_minor(user.dob):
        raise forbidden("Under-18 wallets hold learning credits and cannot be paid out")
    if amount > summary(db, user).payable_inr:
        raise bad_request("insufficient_balance", "Amount is more than the payable balance")
    entry = _payout(db, providers, user, amount, f"withdrawal:{user.id}")
    db.flush()
    return entry
