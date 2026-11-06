"""Endpoints: GET/POST /listings, POST /applications, GET /me/applications

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["listings"])
