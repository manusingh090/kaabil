"""Endpoints: GET /content-pack, POST /sync/events

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["sync"])
