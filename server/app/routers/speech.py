"""Endpoints: POST /speech/asr, POST /speech/tts

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["speech"])
