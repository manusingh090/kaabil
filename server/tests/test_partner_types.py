"""Partner types: each organisation gets its own capabilities, enforced by the server."""
import shutil
import uuid
from datetime import datetime, timezone

import pytest

from app.config import REPO_ROOT
from app.core.roles import Role
from app.models import Credential, Profile
from tests.conftest import make_person

MISSION = {"title": "Check the handpumps", "district": "Pune", "pay_inr": 100}
LISTING = {"type": "job", "title": "Store helper", "district": "Pune"}


@pytest.fixture
def orgs(db, settings):
    return {t: make_person(db, settings, Role.PARTNER, f"+91900020010{i}", t.title(), district="Pune", partner_type=t)
            for i, t in enumerate(["panchayat", "ngo", "employer"])}


def test_capabilities_are_returned_per_type(client, orgs, people):
    caps = {t: set(client.get("/auth/me", headers=p.headers).json()["capabilities"]) for t, p in orgs.items()}
    assert {"post_missions", "mission_templates", "scheme_checker"} <= caps["panchayat"]
    assert not {"post_listings", "talent_pool", "outreach_camp"} & caps["panchayat"]
    assert {"post_missions", "post_listings", "scheme_checker", "outreach_camp"} <= caps["ngo"]
    assert {"post_listings", "talent_pool"} <= caps["employer"]
    assert not {"post_missions", "scheme_checker"} & caps["employer"]
    admin = set(client.get("/auth/me", headers=people["admin"].headers).json()["capabilities"])
    assert {"review_changes", "admin_tools", "district_stats", "talent_pool"} <= admin
    assert client.get("/auth/me", headers=orgs["ngo"].headers).json()["partner_type"] == "ngo"


def test_server_enforces_capabilities(client, orgs):
    assert client.post("/missions", json=MISSION, headers=orgs["panchayat"].headers).status_code == 201
    assert client.post("/listings", json=LISTING, headers=orgs["panchayat"].headers).json()["error"]["code"] == "forbidden"
    assert client.post("/missions", json=MISSION, headers=orgs["employer"].headers).status_code == 403
    assert client.post("/listings", json=LISTING, headers=orgs["employer"].headers).status_code == 201
    assert client.post("/missions", json=MISSION, headers=orgs["ngo"].headers).status_code == 201
    assert client.post("/listings", json=LISTING, headers=orgs["ngo"].headers).status_code == 201
    assert client.get("/partner/talent-pool", headers=orgs["panchayat"].headers).status_code == 403
    assert client.get("/missions/templates", headers=orgs["employer"].headers).status_code == 403


def test_mission_templates_drop_unknown_skills(client, settings, orgs, catalog):
    shutil.copy(REPO_ROOT / "data" / "missions.json", settings.data_dir / "missions.json")
    templates =client.get("/missions/templates", headers=orgs["panchayat"].headers).json()
    assert len(templates) == 5 and templates[0]["id"] == "water_tank_survey" and templates[0]["steps"]
    assert all(t["skill_id"] is None for t in templates)  # documentation/surveying are not in the test skill set


def test_talent_pool_counts_hide_small_numbers(client, db, settings, orgs, catalog):
    students = [make_person(db, settings, Role.STUDENT, f"+91900000100{i}", f"S{i}", district="Pune") for i in range(4)]
    now = datetime.now(timezone.utc)
    for i, s in enumerate(students):
        db.add(Profile(user_id=s.id, facts={}, skills=[{"skill_id": "stitching", "quote": "q", "confidence": 1}],
                       interests={}, constraints={}))
        if i < 3:  # 3 students hold a "design" credential, 1 holds "wiring"
            db.add(Credential(id=uuid.uuid4(), user_id=s.id, vc={"credentialSubject": {"skill": {"id": "design"}}},
                              signature="x", issued_at=now))
    db.add(Credential(id=uuid.uuid4(), user_id=students[3].id, vc={"credentialSubject": {"skill": {"id": "wiring"}}},
                      signature="x", issued_at=now))
    db.commit()
    pool = client.get("/partner/talent-pool", headers=orgs["employer"].headers).json()
    by = {s["skill_id"]: s for s in pool["skills"]}
    assert pool["district"] == "Pune" and pool["students"] == 4 and pool["verified_students"] == 4
    assert by["design"]["verified_credentials"] == 3 and by["design"]["name"] == "design"
    assert by["wiring"]["verified_credentials"] is None  # 1 < 3: hidden
    assert by["stitching"]["students_with_skill"] == 4
    assert "phone" not in str(pool) and "S0" not in str(pool)


def test_admin_must_choose_partner_type(client, people):
    a = people["admin"]
    missing = client.post("/admin/users", json={"role": "partner", "phone": "+919000200050", "name": "X"}, headers=a.headers)
    assert missing.json()["error"]["code"] == "partner_type_required"
    ok = client.post("/admin/users", json={"role": "partner", "partner_type": "employer", "phone": "+919000200050",
                                           "name": "Mill"}, headers=a.headers).json()
    assert ok["partner_type"] == "employer" and "talent_pool" in ok["capabilities"]
    teacher = client.post("/admin/users", json={"role": "teacher", "partner_type": "ngo", "phone": "+919000200051",
                                                "name": "T"}, headers=a.headers).json()
    assert teacher["partner_type"] is None
