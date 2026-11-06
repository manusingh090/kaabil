"""Endpoints: POST /mentors/invite, POST /mentors/verify, GET/POST /threads/{id}/messages, GET/POST /webhooks/whatsapp

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["mentors"])
