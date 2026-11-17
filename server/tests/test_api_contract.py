import asyncio
import inspect
import json
from typing import Any

import pytest
from fastapi.routing import APIRoute

from kaabil.api.common import ApiError, api_error_handler
from kaabil.api.routers import ALL_ROUTERS
from kaabil.main import create_app
from kaabil.schemas.api.chat import ChatTurnOut
from kaabil.schemas.domain import SchemeResult
from scripts.export_openapi import OUT, render
from tests.examples import NOTICE, clause

ROUTES = [r for router in ALL_ROUTERS for r in router.routes if isinstance(r, APIRoute)]
VALID_ROLES = {"public", "student", "teacher", "partner", "mentor", "admin"}


def test_openapi_json_is_up_to_date() -> None:
    assert OUT.read_text(encoding="utf-8") == render(), "run: python -m scripts.export_openapi"


def test_every_contract_operation_is_covered_by_these_tests() -> None:
    spec = create_app().openapi()
    in_contract = {(m.upper(), p) for p, ops in spec["paths"].items() for m in ops if p != "/health"}
    in_tests = {(m, r.path) for r in ROUTES for m in r.methods or ()}
    assert in_contract == in_tests


def test_operation_ids_are_unique() -> None:
    spec = create_app().openapi()
    ids = [op["operationId"] for path in spec["paths"].values() for op in path.values()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("route", ROUTES, ids=lambda r: f"{sorted(r.methods)[0]} {r.path}")
def test_every_endpoint_says_who_may_call_it(route: APIRoute) -> None:
    extra = route.openapi_extra or {}
    assert extra.get("x-roles"), "add openapi_extra=roles(...)"
    assert set(extra["x-roles"]) <= VALID_ROLES
    needs_token = any(dep.call.__class__.__name__ == "HTTPBearer" for dep in route.dependant.dependencies)
    assert needs_token == ("public" not in extra["x-roles"])


@pytest.mark.parametrize("route", ROUTES, ids=lambda r: f"{sorted(r.methods)[0]} {r.path}")
def test_unbuilt_endpoints_answer_501(route: APIRoute) -> None:
    params = inspect.signature(route.endpoint).parameters
    args: dict[str, Any] = dict.fromkeys(params)
    with pytest.raises(ApiError) as caught:
        route.endpoint(**args)
    assert caught.value.status == 501


def test_errors_use_the_shared_shape() -> None:
    response = asyncio.run(api_error_handler(None, ApiError(501, "not_implemented", "later")))  # type: ignore[arg-type]
    assert response.status_code == 501
    assert json.loads(bytes(response.body)) == {"error": {"code": "not_implemented", "message": "later"}}


def test_rahul_sees_not_eligible_with_the_clause() -> None:
    """docs/KAABIL.md: the AI says marks and income are met; the regular-course rule vetoes."""
    regular = clause("3.1", "Students pursuing regular courses (not correspondence or distance mode).")
    marks = clause("2.1", "Above 80th percentile of successful candidates in Class 12.")
    result = SchemeResult.model_validate(
        {
            "scheme_id": "central_sector_scholarship",
            "scheme_name": "Central Sector Scheme of Scholarship for College and University Students",
            "status": "not_eligible",
            "criteria": [
                {
                    "criterion_id": "marks",
                    "text": "Above the 80th percentile",
                    "ai_verdict": "met",
                    "rule_verdict": "met",
                    "final": "met",
                    "clause": marks.model_dump(),
                    "reason": "85th percentile",
                },
                {
                    "criterion_id": "regular_course",
                    "text": "Regular course only",
                    "ai_verdict": "met",
                    "rule_verdict": "not_met",
                    "final": "not_met",
                    "clause": regular.model_dump(),
                    "reason": "B.Com by distance learning is not a regular course",
                },
            ],
            "amounts": [{"label": "Years 1 to 3 of a degree", "rupees": 12000, "period": "year"}],
            "deadline": {"closes_on": "2026-12-31"},
            "deadline_passed": False,
            "apply_url": NOTICE,
            "rule_version": 1,
        }
    )
    turn = ChatTurnOut.model_validate(
        {
            "message_id": "msg-00000042",
            "thread_id": "665f1c2ab3e4d5f6a7b8c9d0",
            "workflow": "eligibility",
            "stage": "eligibility_results",
            "reply_text": "...",
            "cards": [{"kind": "scheme", "result": result}],
        }
    )
    assert turn.cards[0].kind == "scheme"


def test_readback_stage_needs_a_summary() -> None:
    base = {
        "message_id": "msg-00000043",
        "thread_id": "665f1c2ab3e4d5f6a7b8c9d0",
        "workflow": "profile",
        "stage": "readback",
        "reply_text": "Is this right?",
    }
    with pytest.raises(ValueError, match="readback"):
        ChatTurnOut.model_validate(base)
    ChatTurnOut.model_validate({**base, "readback": "You help on the farm and repair phones."})
