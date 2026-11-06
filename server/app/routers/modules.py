"""Endpoints: POST /modules, POST /modules/{id}/process, POST /modules/{id}/buy, POST /webhooks/razorpay

Contract: infra/openapi.yaml (frozen at noon on day 1).
"""
from fastapi import APIRouter

router = APIRouter(tags=["modules"])
