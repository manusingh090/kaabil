"""Auth, consent, profile (Kahani), careers (Career GPS), Future Self, plan, eligibility (Haq)."""
import json

from app.models import Profile
from tests.conftest import StubLLM, set_facts


def login(client, phone, **extra):
    assert client.post("/auth/otp", json={"phone": phone}).json() == {"sent": True, "provider": "dev"}
    r = client.post("/auth/verify", json={"phone": phone, "code": "123456", **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_signup_login_and_me(client):
    first = login(client, "98000 00001", name="Pooja", district="Pune", dob="2010-05-01")
    assert first["is_new"] and first["user"]["role"] == "student" and first["user"]["district"] == "Pune"
    again = login(client, "+91 98000 00001")
    assert not again["is_new"] and again["user"]["id"] == first["user"]["id"]
    headers = {"Authorization": f"Bearer {again['access_token']}"}
    assert client.get("/auth/me", headers=headers).json()["name"] == "Pooja"
    assert client.patch("/auth/me", json={"lang": "mr"}, headers=headers).json()["lang"] == "mr"
    assert "phone" not in json.dumps(client.get("/auth/me", headers=headers).json())


def test_auth_errors(client):
    assert client.post("/auth/verify", json={"phone": "9800000001", "code": "000000"}).status_code == 401
    assert client.post("/auth/otp", json={"phone": "12"}).json()["error"]["code"] == "invalid_phone"
    assert client.post("/auth/verify", json={"phone": "9800000001", "code": "123456", "role": "admin"}).status_code == 422
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer junk"}).json()["error"]["code"] == "invalid_token"


def test_login_only_never_creates_accounts(client, people, catalog):
    r = client.post("/auth/verify", json={"phone": "9811111111", "code": "123456", "create": False})
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_account"
    assert client.post("/auth/verify", json={"phone": "9811111111", "code": "123456", "create": False}).status_code == 404
    ok = client.post("/auth/verify", json={"phone": people["partner"].phone, "code": "123456", "create": False})
    assert ok.json()["user"]["role"] == "partner" and not ok.json()["is_new"]
    skills = client.get("/skills", headers=people["partner"].headers).json()
    assert [s["id"] for s in skills] == ["accounts", "caring", "design", "stitching", "wiring"]


def test_role_guard(client, people):
    r = client.get("/attempts/pending", headers=people["student"].headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


def test_consent_grant_list_revoke(client, people):
    h = people["student"].headers
    c = client.post("/consent", json={"kind": "app_use", "audio_key": f"audio/{people['student'].id}/c.m4a"}, headers=h)
    assert c.status_code == 201
    client.post("/consent", json={"kind": "guardian", "granted_by": "guardian"}, headers=h)
    me = client.get("/auth/me", headers=h).json()
    assert me["consent_at"] and me["guardian_consent"]
    guardian = [x for x in client.get("/consent", headers=h).json() if x["kind"] == "guardian"][0]
    assert client.post(f"/consent/{guardian['id']}/revoke", headers=h).json()["revoked_at"]
    assert client.get("/auth/me", headers=h).json()["guardian_consent"] is False


STORY = ["Main roz maa ke saath silai karti hoon.", "Mujhe kadhai ke design banana pasand hai!",
         "Mera number 9876543210 hai."]


def test_extract_profile_offline_tagger(client, people, catalog):
    r = client.post("/profile/extract", json={"transcripts": STORY, "lang": "hi"}, headers=people["student"].headers)
    body = r.json()
    assert r.status_code == 200 and body["source"] == "offline_tagger" and body["version"] == 1
    by_id = {s["skill_id"]: s for s in body["skills"]}
    assert set(by_id) == {"stitching", "design"}
    assert by_id["stitching"]["quote"] == "Main roz maa ke saath silai karti hoon." and by_id["stitching"]["name"] == "stitching"


def test_extract_profile_llm_validator_drops_hallucinations(client, app, people, catalog):
    app.state.providers.llm = llm = StubLLM(json.dumps({
        "skills": [{"skill_id": "stitching", "quote": "main  ROZ maa ke saath silai karti hoon.", "confidence": 0.9},
                   {"skill_id": "wiring", "quote": "I fix fans", "confidence": 0.8},
                   {"skill_id": "made_up", "quote": "silai", "confidence": 0.8}],
        "interest_career_ids": ["textile_designer", "astronaut"]}))
    body = client.post("/profile/extract", json={"transcripts": STORY}, headers=people["student"].headers).json()
    assert body["source"] == "llm"
    assert [s["skill_id"] for s in body["skills"]] == ["stitching"]
    assert body["interests"]["career_ids"] == ["textile_designer"]
    assert "9876543210" not in llm.prompts[0] and "[phone]" in llm.prompts[0]


def test_profile_update_merges_and_validates(client, people, catalog):
    h = people["student"].headers
    client.put("/profile/me", json={"facts": {"class": 10, "gender": "female"}}, headers=h)
    body = client.put("/profile/me", json={"facts": {"gender": None, "family_income": 100000},
                                           "constraints": {"budget_inr": 20000}}, headers=h).json()
    assert body["facts"] == {"class": 10, "family_income": 100000} and body["constraints"] == {"budget_inr": 20000}
    bad = client.put("/profile/me", json={"skills": [{"skill_id": "nope", "quote": "x"}]}, headers=h)
    assert bad.json()["error"]["code"] == "unknown_skill"


def test_career_gps_fits_and_wildcards(client, people, catalog):
    h = people["student"].headers
    client.post("/profile/extract", json={"transcripts": STORY}, headers=h)
    client.put("/profile/me", json={"constraints": {"budget_inr": 40000, "can_migrate": False}}, headers=h)
    body = client.get("/careers/recommend", headers=h).json()
    fits = [c["id"] for c in body["fits"]]
    wild = [c["id"] for c in body["wildcards"]]
    assert len(fits) == 3 and len(wild) == 2 and not set(fits) & set(wild)
    assert fits[0] == "textile_designer"
    assert "tailor" not in wild  # TOP_20_COMMON from data/common_careers.json
    top = body["fits"][0]
    assert top["title_local"] == "टेक्सटाइल डिज़ाइनर" and top["reasons"] and set(top["breakdown"]) == {"similarity", "demand", "reach", "wage"}


def test_future_self_template_fallback_is_grounded(client, people, catalog):
    body = client.post("/future-self/ask", json={"career_id": "textile_designer", "question": "Kitna kamaungi?"},
                       headers=people["student"].headers).json()
    assert body["source"] == "template" and not body["fallback"]
    assert all(s["cites"] and set(s["cites"]) <= set(body["record_ids"]) for s in body["sentences"])
    assert any("₹12000" in s["text"] for s in body["sentences"])
    assert set(body["record_ids"]) == {"textile_designer", "c_design", "c_silai", "e_nift"}


def test_future_self_llm_answer_is_filtered(client, app, people, catalog):
    app.state.providers.llm = StubLLM(json.dumps({"sentences": [
        {"text": "Shuruat mein 12000 milenge.", "cites": ["textile_designer"]},
        {"text": "Aap crorepati banoge.", "cites": []},
        {"text": "Google mein naukri.", "cites": ["google"]}]}))
    body = client.post("/future-self/ask", json={"career_id": "textile_designer", "question": "Paisa?"},
                       headers=people["student"].headers).json()
    assert body["source"] == "llm" and [s["text"] for s in body["sentences"]] == ["Shuruat mein 12000 milenge."]
    app.state.providers.llm = StubLLM(json.dumps({"sentences": [{"text": "x", "cites": ["nope"]}]}))
    body = client.post("/future-self/ask", json={"career_id": "textile_designer", "question": "Kuch aur?"},
                       headers=people["student"].headers).json()
    assert body["fallback"] and body["sentences"][0]["text"].startswith("Abhi pata nahi")
    assert client.post("/future-self/ask", json={"career_id": "nope", "question": "?"},
                       headers=people["student"].headers).status_code == 404


def test_plan_has_courses_and_exam_milestones(client, people, catalog):
    h = people["student"].headers
    plan = client.post("/plan", json={"career_id": "textile_designer", "weekly_hours": 5}, headers=h).json()
    tasks = [t for w in plan["weeks"] for t in w["tasks"]]
    assert {t["course_id"] for t in tasks} == {"c_design", "c_silai"}
    assert sum(t["hours"] for t in tasks) == 14 and all(sum(t["hours"] for t in w["tasks"]) <= 5 for w in plan["weeks"])
    assert client.get("/plan/me", headers=h).json()["id"] == plan["id"]


def test_eligibility_maybe_then_eligible(client, db, people, catalog):
    h = people["student"].headers
    set_facts(db, people["student"].id, **{"class": 10, "school_type": "government", "family_income": 180000,
                                           "gender": "female"})
    body = client.post("/eligibility/check", json={}, headers=h).json()
    by_id = {r["scheme_id"]: r for r in body["results"]}
    assert by_id["girls_bonus"]["result"] == "eligible" and by_id["college_only"]["result"] == "no"
    assert by_id["nmmss"]["result"] == "maybe" and by_id["nmmss"]["ask_fact"] == "nmms_exam_passed"
    assert [r["result"] for r in body["results"]] == ["eligible", "maybe", "no"]
    assert {"text": "family_income is at most 350000", "result": "true"} in by_id["nmmss"]["reasons"]
    again = client.post("/eligibility/check", json={"facts": {"nmms_exam_passed": True}}, headers=h).json()
    assert again["results"][0]["scheme_id"] == "nmmss" and again["results"][0]["result"] == "eligible"
    teacher = client.post("/eligibility/check", json={"facts": {"class": 9}}, headers=people["teacher"].headers).json()
    assert teacher["facts_used"] == {"class": 9}
    assert db.get(Profile, people["student"].id).facts.get("nmms_exam_passed") is None  # check never writes facts
