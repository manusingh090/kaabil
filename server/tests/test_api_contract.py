import asyncio
import inspect
import json
from typing import Any

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from kaabil.controllers import ALL_ROUTERS
from kaabil.core.http import ApiError, api_error_handler
from kaabil.dto.chat import ChatTurnOut, ProfileCardOut
from kaabil.main import create_app
from scripts.export_openapi import OUT, render
from tests.examples import OID, RAHUL_FIELDS

ROUTES = [r for router in ALL_ROUTERS for r in router.routes if isinstance(r, APIRoute)]
# Built endpoints are async; the ones still waiting to be built are plain functions that answer 501.
UNBUILT = [r for r in ROUTES if not inspect.iscoroutinefunction(r.endpoint)]


def _uses_bearer(dependant: Dependant) -> bool:
    return any(
        dep.call.__class__.__name__ == "HTTPBearer" or _uses_bearer(dep) for dep in dependant.dependencies
    )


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
    assert _uses_bearer(route.dependant) == ("public" not in extra["x-roles"])


@pytest.mark.parametrize("route", UNBUILT, ids=lambda r: f"{sorted(r.methods)[0]} {r.path}")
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


def test_saved_profile_reply_carries_rahuls_card() -> None:
    """docs/PROFILE_FLOW.md section 7: Rahul agrees at read-back, the profile is saved."""
    turn = ChatTurnOut.model_validate(
        {
            "message_id": "msg-00000042",
            "thread_id": OID,
            "workflow": "profile",
            "stage": "saved",
            "reply_text": "आपकी प्रोफ़ाइल सेव हो गई। आपका काबिल कार्ड तैयार है।",
            "cards": [
                {
                    "kind": "profile",
                    "card": {
                        "first_name": "Rahul",
                        "strengths": RAHUL_FIELDS["skills"],
                        "interests": RAHUL_FIELDS["interests"],
                        "goals": RAHUL_FIELDS["goals"],
                        "proud_moment": RAHUL_FIELDS["proud_moment"],
                    },
                }
            ],
        }
    )
    assert isinstance(turn.cards[0], ProfileCardOut)
    assert turn.cards[0].card.first_name == "Rahul"
    assert "verified" not in turn.cards[0].card.model_dump(), "no one checks the card"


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
