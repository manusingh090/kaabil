"""Endpoints: GET/POST /missions, POST /missions/{id}/attempts, POST /attempts/{id}/approve

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["missions"])
