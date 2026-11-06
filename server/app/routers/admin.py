"""Endpoints: GET /admin/review-queue, POST /admin/review/{id}

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["admin"])
