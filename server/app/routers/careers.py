"""Endpoints: GET /careers/recommend, POST /future-self/ask

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["careers"])
