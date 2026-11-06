"""Endpoints: POST /kahani/next, POST /profile/extract, GET/PUT /profile/me

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["profile"])
