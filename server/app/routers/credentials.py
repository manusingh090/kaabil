"""Endpoints: POST /credentials/issue, GET /credentials/verify/{id}, GET /me/credentials

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["credentials"])
