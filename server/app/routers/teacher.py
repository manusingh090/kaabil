"""Endpoints: GET /teacher/class, GET /teacher/flags, POST /nominations

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["teacher"])
