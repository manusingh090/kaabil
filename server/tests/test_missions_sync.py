"""Gaon Missions, Proof of Skill, wallet, outbox sync and content packs."""
import io
import json
import uuid
import zipfile
from datetime import datetime, timedelta, timezone

from app.models import Event, MissionAttempt


def post_mission(client, people, **over):
    body = {"title": "Photograph the water tank", "steps": ["tank", "outlet"], "skill_id": "design", "pay_inr": 150,
            "district": "Pune", **over}
    r = client.post("/missions", json=body, headers=people["partner"].headers)
    assert r.status_code == 201, r.text
    return r.json()


def attempt(client, person, mission_id, n_photos=2, **over):
    keys = [f"photo/{person.id}/{i}.jpg" for i in range(n_photos)]
    return client.post(f"/missions/{mission_id}/attempts",
                       json={"photo_keys": keys, "transcript": "Tank leak hai", **over}, headers=person.headers)


def test_mission_lifecycle_minor_gets_credits_and_credential(client, people, catalog):
    mission = post_mission(client, people)
    s = people["student"]
    assert [m["id"] for m in client.get("/missions", headers=s.headers).json()] == [mission["id"]]
    a = attempt(client, s, mission["id"]).json()
    assert a["teacher_status"] == "pending" and a["ai_check"]["status"] == "pass"
    assert [x["id"] for x in client.get("/attempts/pending", headers=people["teacher"].headers).json()] == [a["id"]]
    assert client.get("/attempts/pending", headers=people["teacher2"].headers).json() == []
    assert client.post(f"/attempts/{a['id']}/approve", json={}, headers=people["teacher2"].headers).status_code == 403

    out = client.post(f"/attempts/{a['id']}/approve", json={"note": "Shabash"}, headers=people["teacher"].headers).json()
    assert out["attempt"]["teacher_status"] == "approved"
    assert out["wallet_entry"]["kind"] == "credit" and out["wallet_entry"]["amount_inr"] == 150
    cred = out["credential"]
    assert cred["vc"]["credentialSubject"]["skill"]["id"] == "design"
    assert cred["verify_url"].endswith(f"/credentials/verify/{cred['id']}")

    assert client.get(f"/credentials/verify/{cred['id']}").json()["valid"] is True
    assert client.post("/credentials/verify", json={"vc": cred["vc"], "signature": cred["signature"]}).json()["valid"]
    tampered = json.loads(json.dumps(cred["vc"]).replace("Pooja", "Poojb"))
    assert client.post("/credentials/verify", json={"vc": tampered, "signature": cred["signature"]}).json()["valid"] is False
    assert [c["id"] for c in client.get("/me/credentials", headers=s.headers).json()] == [cred["id"]]

    w = client.get("/wallet", headers=s.headers).json()
    assert w["is_minor"] and w["credits_inr"] == 150 and w["payable_inr"] == 0
    assert client.post("/wallet/payout", json={"amount_inr": 10}, headers=s.headers).status_code == 403
    again = client.post(f"/attempts/{a['id']}/approve", json={}, headers=people["teacher"].headers)
    assert again.json()["error"]["code"] == "already_reviewed"


def test_adult_is_paid_out(client, people, catalog):
    mission = post_mission(client, people, pay_inr=200)
    a = attempt(client, people["adult"], mission["id"]).json()
    entry = client.post(f"/attempts/{a['id']}/approve", json={}, headers=people["teacher"].headers).json()["wallet_entry"]
    assert entry["kind"] == "payout" and entry["amount_inr"] == -200 and entry["provider"] == "mock"
    w = client.get("/wallet", headers=people["adult"].headers).json()
    assert (w["earnings_inr"], w["paid_out_inr"], w["payable_inr"]) == (200, 200, 0)


def test_attempt_rules(client, people, catalog):
    mission = post_mission(client, people)
    s = people["student"]
    foreign = client.post(f"/missions/{mission['id']}/attempts", json={"photo_keys": [f"photo/{uuid.uuid4()}/x.jpg"]},
                          headers=s.headers)
    assert foreign.json()["error"]["code"] == "invalid_key"
    weak = attempt(client, s, mission["id"], n_photos=0, transcript="").json()
    assert weak["ai_check"]["status"] == "needs_review"
    fixed_id = str(uuid.uuid4())
    first = attempt(client, s, mission["id"], id=fixed_id).json()
    assert attempt(client, s, mission["id"], id=fixed_id).json()["id"] == first["id"]  # idempotent retry
    assert client.post("/missions", json={"title": "abc", "district": "Pune"}, headers=s.headers).status_code == 403
    assert client.get(f"/missions/{mission['id']}/attempts", headers=people["partner2"].headers).status_code == 403
    assert len(client.get(f"/missions/{mission['id']}/attempts", headers=people["partner"].headers).json()) == 2


def test_sync_is_idempotent_and_relays_through_the_hub(client, db, people, catalog):
    mission = post_mission(client, people)
    s, t = people["student"], people["teacher"]
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    events = [
        {"id": str(uuid.uuid4()), "type": "profile.facts_updated", "payload": {"facts": {"class": 10}}, "created_at": now},
        {"id": str(uuid.uuid4()), "type": "mission_attempt.created", "created_at": now,
         "payload": {"attempt_id": attempt_id, "mission_id": mission["id"], "photo_keys": [f"photo/{s.id}/a.jpg"]}},
        {"id": str(uuid.uuid4()), "type": "future.thing", "payload": {}, "created_at": now},
        {"id": str(uuid.uuid4()), "type": "application.created", "payload": {"target_type": "bogus", "target_id": "x"},
         "created_at": now},
    ]
    out = client.post("/sync/events", json={"events": events}, headers=s.headers).json()
    assert len(out["accepted"]) == 3 and len(out["rejected"]) == 1 and out["duplicates"] == []
    # The same batch relayed by the teacher hub later: every event is a duplicate, nothing is applied twice.
    relayed = [{**e, "user_id": str(s.id)} for e in events]
    out = client.post("/sync/events", json={"source": "hub", "hub_device_id": "phone-b", "events": relayed},
                      headers=t.headers).json()
    assert len(out["duplicates"]) == 4 and out["accepted"] == []
    assert db.query(MissionAttempt).filter_by(id=uuid.UUID(attempt_id)).count() == 1
    assert {e.status for e in db.query(Event)} == {"applied", "stored", "rejected"}
    # Hub relay of a new event for the teacher's own student is accepted; for an outsider it is refused.
    new = {"id": str(uuid.uuid4()), "type": "consent.granted", "payload": {"kind": "voice"}, "created_at": now,
           "user_id": str(s.id)}
    assert client.post("/sync/events", json={"source": "hub", "events": [new]}, headers=t.headers).json()["accepted"]
    outsider = {**new, "id": str(uuid.uuid4()), "user_id": str(people["outsider"].id)}
    assert client.post("/sync/events", json={"source": "hub", "events": [outsider]}, headers=t.headers).json()["rejected"]


def test_content_pack_and_since_filter(client, people, catalog):
    h = people["student"].headers
    r = client.get("/content-pack", headers=h)
    assert r.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert {"careers.json", "schemes.json", "skills.json", "manifest.json", "prompts/profile.txt"} <= set(zf.namelist())
    careers = json.loads(zf.read("careers.json"))
    assert len(careers) == 6 and "embedding" not in careers[0]
    later = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(client.get("/content-pack", params={"since": later}, headers=h).content))
                          .read("manifest.json"))
    assert manifest["counts"] == {"careers": 0, "courses": 0, "exams": 0, "schemes": 0, "skills": 0}
