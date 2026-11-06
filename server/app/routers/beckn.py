"""Endpoints: POST /beckn/search, POST /beckn/on_search

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["beckn"])
