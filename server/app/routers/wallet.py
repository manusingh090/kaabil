"""Endpoints: GET /wallet, POST /wallet/payout

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["wallet"])
