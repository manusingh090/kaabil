"""Door Openers + WhatsApp, listings, teacher modules + payments, facilitator mode, admin, uploads, speech, beckn."""
import hashlib
import hmac
import json

from app.models import Scheme

MENTOR_PHONE = "+919000300001"


def sign(secret: str, body: bytes, prefix: str = "") -> str:
    return prefix + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def invite(client, people):
    r = client.post("/mentors/invite", json={"phone": MENTOR_PHONE, "name": "Ravi", "workplace": "Textile unit",
                                             "student_id": str(people["student"].id)}, headers=people["teacher"].headers)
    assert r.status_code == 201, r.text
    return r.json()


def wa_post(client, payload, secret="wa-secret"):
    body = json.dumps(payload).encode()
    return client.post("/webhooks/whatsapp", content=body, headers={"x-hub-signature-256": sign(secret, body, "sha256="),
                                                                     "content-type": "application/json"})


def wa_msg(msg_id, text=None, audio_id=None):
    msg = {"from": MENTOR_PHONE.lstrip("+"), "id": msg_id, "type": "audio" if audio_id else "text"}
    if audio_id:
        msg["audio"] = {"id": audio_id}
    else:
        msg["text"] = {"body": text}
    return {"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}


class StubWhatsApp:
    configured = True

    def __init__(self, real):
        self.real, self.sent = real, []

    def verify_signature(self, body, header):
        return self.real.verify_signature(body, header)

    def send_text(self, to, text):
        self.sent.append(("text", to, text))

    def send_template(self, to, name="hello_world", lang="en_US"):
        self.sent.append(("template", to, name))

    def download_media(self, media_id):
        return b"OggS-fake-voice", "audio/ogg"


def test_door_opener_flow_with_whatsapp(client, app, people):
    app.state.providers.whatsapp = wa = StubWhatsApp(app.state.providers.whatsapp)
    inv = invite(client, people)
    assert len(inv["join_code"]) == 6
    s, t = people["student"], people["teacher"]
    assert client.post("/mentors/invite", json={"phone": "+919000300002", "name": "X", "student_id": str(s.id)},
                       headers=people["teacher2"].headers).status_code == 403

    # Unverified mentor cannot post; OTP verification fixes that.
    mentor = client.post("/mentors/verify", json={"phone": MENTOR_PHONE, "code": "123456"}).json()
    mh = {"Authorization": f"Bearer {mentor['access_token']}"}
    thread_id = inv["thread_id"]
    for who in (s.headers, t.headers, mh):
        assert [x["id"] for x in client.get("/threads", headers=who).json()] == [thread_id]
    assert client.get(f"/threads/{thread_id}/messages", headers=people["outsider"].headers).status_code == 403
    student_view = client.get("/threads", headers=s.headers).text
    assert "9000300001" not in student_view and "phone" not in student_view

    # WhatsApp: unsigned rejected; messages before JOIN ignored; JOIN opens the window; text + voice land in the thread.
    assert client.post("/webhooks/whatsapp", json=wa_msg("w0", "hi")).status_code == 401
    assert wa_post(client, wa_msg("w1", "hello early")).json()["stored"] == 0
    assert wa_post(client, wa_msg("w2", f"JOIN {inv['join_code']}")).json()["stored"] == 0
    assert wa_post(client, wa_msg("w3", "Haan Pooja, textile mein bahut kaam hai")).json()["stored"] == 1
    assert wa_post(client, wa_msg("w3", "duplicate delivery")).json()["stored"] == 0
    assert wa_post(client, wa_msg("w4", audio_id="media-1")).json()["stored"] == 1
    msgs = client.get(f"/threads/{thread_id}/messages", headers=t.headers).json()
    assert [m["via"] for m in msgs] == ["whatsapp", "whatsapp"]
    assert msgs[1]["audio_key"].startswith("audio/") and msgs[0]["text"].startswith("Haan Pooja")
    assert client.get("/uploads/object", params={"key": msgs[1]["audio_key"]}, headers=s.headers).content == b"OggS-fake-voice"

    # Student reply in the app is stored and forwarded inside the 24 h window.
    r = client.post(f"/threads/{thread_id}/messages", json={"text": "Dhanyavaad bhaiya"}, headers=s.headers)
    assert r.status_code == 201 and wa.sent == [("text", "919000300001", "Dhanyavaad bhaiya")]


def test_whatsapp_verify_handshake(client):
    ok = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me",
                                                  "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    assert client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "x",
                                                    "hub.challenge": "42"}).status_code == 403


def test_listings_and_applications(client, db, people, catalog):
    rule = {"in": [{"var": "class"}, [10, 11, 12]]}
    listing = client.post("/listings", json={"type": "apprenticeship", "title": "Tailoring apprentice", "district": "Pune",
                                             "stipend_inr": 6000, "rule": rule}, headers=people["partner"].headers).json()
    bad = client.post("/listings", json={"type": "job", "title": "Bad rule", "district": "Pune", "rule": {"zz": 1}},
                      headers=people["partner"].headers)
    assert bad.json()["error"]["code"] == "invalid_rule"
    s = people["student"]
    seen = client.get("/listings", headers=s.headers).json()
    assert seen[0]["eligibility"] == "maybe" and seen[0]["ask_fact"] == "class"
    assert client.post("/applications", json={"target_type": "listing", "target_id": listing["id"]}, headers=s.headers).status_code == 201
    dup = client.post("/applications", json={"target_type": "listing", "target_id": listing["id"]}, headers=s.headers)
    assert dup.json()["error"]["code"] == "already_applied"
    assert client.post("/applications", json={"target_type": "scheme", "target_id": "nope"}, headers=s.headers).status_code == 404
    assert len(client.get(f"/listings/{listing['id']}/applications", headers=people["partner"].headers).json()) == 1
    assert client.get(f"/listings/{listing['id']}/applications", headers=people["partner2"].headers).status_code == 403
    assert client.get("/partner/listings", headers=people["partner"].headers).json()[0]["applications"] == 1
    assert len(client.get("/me/applications", headers=s.headers).json()) == 1


LESSON = ("Aaj hum paani bachana seekhenge. Baarish ka paani tank mein jama karo. Tapak sinchai se kam paani lagta hai. "
          "Nal band rakhna aasaan aadat hai. Talaab ki safai milkar karein. Har boond keemti hai.")


def make_module(client, people, price=19):
    m = client.post("/modules", json={"title": "Paani bachao", "price_inr": price, "transcript": LESSON},
                    headers=people["teacher"].headers).json()
    processed = client.post(f"/modules/{m['id']}/process", headers=people["teacher"].headers)
    assert processed.status_code == 202
    ready = client.get(f"/modules/{m['id']}", headers=people["teacher"].headers).json()
    assert ready["status"] == "ready", ready
    assert client.post(f"/modules/{m['id']}/publish", headers=people["teacher"].headers).json()["status"] == "published"
    return ready


def test_module_processing_fallback_and_mock_purchase(client, people):
    module = make_module(client, people)
    assert 1 <= len(module["lessons"]) <= 6 and module["lessons"][0]["quiz"]
    quiz = module["lessons"][0]["quiz"][0]
    assert "____" in quiz["question"] and 0 <= quiz["answer_idx"] < len(quiz["options"])
    s = people["student"]
    locked = client.get(f"/modules/{module['id']}", headers=s.headers).json()
    assert locked["locked"] and locked["lessons"] == []
    buy = client.post(f"/modules/{module['id']}/buy", headers=s.headers).json()
    assert buy["provider"] == "mock" and buy["status"] == "paid" and buy["amount_inr"] == 19
    assert client.get(f"/modules/{module['id']}", headers=s.headers).json()["locked"] is False
    assert client.get("/wallet", headers=people["teacher"].headers).json()["earnings_inr"] == 19


def test_module_translation_via_llm(client, app, people):
    from tests.conftest import StubLLM

    app.state.providers.llm = StubLLM(
        json.dumps({"lessons": [{"title": "Paani", "text": "Paani bachao.", "quiz": [
            {"question": "Kya bachayein?", "options": ["Paani", "Hawa"], "answer_idx": 0}]}]}),
        json.dumps({"texts": ["पाणी वाचवा."]}))
    m = client.post("/modules", json={"title": "Paani bachao", "transcript": LESSON}, headers=people["teacher"].headers).json()
    client.post(f"/modules/{m['id']}/process", headers=people["teacher"].headers)
    lessons = client.get(f"/modules/{m['id']}", headers=people["teacher"].headers).json()["lessons"]
    assert sorted((l["lang"], l["text"]) for l in lessons) == [("hi", "Paani bachao."), ("mr", "पाणी वाचवा.")]


class PendingPayments:
    name, key_id = "razorpay", "rzp_test_123"

    def __init__(self, real):
        self.real = real

    def create_order(self, amount_inr, receipt):
        from app.services.payments import Order
        return Order("razorpay", "order_TEST1", amount_inr, "created", self.key_id)

    def verify_webhook(self, body, signature):
        return self.real.verify_webhook(body, signature)


def test_razorpay_webhook_marks_purchase_paid(client, app, people):
    module = make_module(client, people)
    app.state.providers.payments = PendingPayments(app.state.providers.payments)
    s = people["student"]
    buy = client.post(f"/modules/{module['id']}/buy", headers=s.headers).json()
    assert (buy["status"], buy["key_id"]) == ("created", "rzp_test_123")
    event = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1",
                                                                                        "order_id": "order_TEST1"}}}}).encode()
    assert client.post("/webhooks/razorpay", content=event, headers={"x-razorpay-signature": "bad"}).status_code == 401
    ok = client.post("/webhooks/razorpay", content=event, headers={"x-razorpay-signature": sign("rzp-secret", event)})
    assert ok.json() == {"ok": True, "updated": True}
    assert client.get(f"/modules/{module['id']}", headers=s.headers).json()["locked"] is False


def test_facilitator_roster_flags_and_nominations(client, db, people, catalog):
    from tests.conftest import set_facts
    set_facts(db, people["student"].id, **{"class": 10, "gender": "female", "school_type": "government",
                                           "family_income": 100000})
    t = people["teacher"]
    roster = client.get("/teacher/class", headers=t.headers).json()
    assert {r["name"] for r in roster} == {"Pooja", "Arjun"}
    kinds = {(f["student_name"], f["kind"]) for f in client.get("/teacher/flags", headers=t.headers).json()}
    assert ("Pooja", "scholarship_unclaimed") in kinds and ("Pooja", "needs_fact") in kinds and ("Arjun", "no_profile") in kinds
    n = client.post("/nominations", json={"student_id": str(people["student"].id), "target_type": "scheme",
                                          "target_id": "nmmss"}, headers=t.headers)
    assert n.status_code == 201
    assert len(client.get("/nominations", headers=people["student"].headers).json()) == 1
    assert client.post("/nominations", json={"student_id": str(people["outsider"].id), "target_type": "scheme",
                                             "target_id": "nmmss"}, headers=t.headers).status_code == 403
    klass = client.post("/teacher/classes", json={"grade": 9}, headers=people["teacher2"].headers).json()
    assert client.post(f"/teacher/classes/{klass['id']}/students", json={"student_ids": [str(people["outsider"].id)]},
                       headers=people["teacher2"].headers).status_code == 204
    assert [r["name"] for r in client.get("/teacher/class", headers=people["teacher2"].headers).json()] == ["Other"]


def test_admin_review_queue_reminders_and_stats(client, app, db, people, catalog):
    from tests.conftest import set_facts
    a = people["admin"]
    change = client.post("/admin/change-requests", json={"target_table": "schemes", "target_id": "nmmss",
                                                         "payload": {"benefit_inr": 15000}, "reason": "2026 notice"},
                         headers=people["partner"].headers).json()
    assert [c["id"] for c in client.get("/admin/review-queue", headers=a.headers).json()] == [change["id"]]
    assert client.get("/admin/review-queue", headers=people["partner"].headers).status_code == 403
    assert client.post(f"/admin/review/{change['id']}", json={"approve": True}, headers=a.headers).json()["status"] == "approved"
    db.expire_all()
    scheme = db.get(Scheme, "nmmss")
    assert (scheme.benefit_inr, scheme.version) == (15000, 2)
    assert client.post(f"/admin/review/{change['id']}", json={"approve": True}, headers=a.headers).status_code == 409
    bad = client.post("/admin/change-requests", json={"target_table": "schemes", "target_id": "x", "payload": {
        "name": "X", "rule": {"bogus": 1}}}, headers=a.headers).json()
    assert client.post(f"/admin/review/{bad['id']}", json={"approve": True}, headers=a.headers).json()["error"]["code"] == "invalid_rule"

    set_facts(db, people["student"].id, **{"class": 10, "school_type": "government", "family_income": 100000})
    sent = client.post("/admin/reminders/run", headers=a.headers).json()
    assert sent["sent"] == 1  # nmmss deadline is today, Pooja is "maybe" and has not applied
    sms = app.state.providers.sms.sent
    assert sms[0][0] == people["student"].phone and "NMMSS" in sms[0][1]

    stats = client.get("/admin/stats", headers=a.headers).json()
    assert stats["students_onboarded"] == 3 and stats["scholarships_found"] >= 0
    partner = client.post("/admin/users", json={"role": "partner", "partner_type": "ngo", "phone": "+919000200009", "name": "NGO"}, headers=a.headers)
    assert partner.status_code == 201 and partner.json()["role"] == "partner"


def test_uploads_local_roundtrip_and_permissions(client, people):
    s = people["student"]
    signed = client.post("/uploads/sign", json={"kind": "audio", "ext": "m4a", "content_type": "audio/mp4"},
                         headers=s.headers).json()
    assert signed["key"].startswith(f"audio/{s.id}/") and signed["method"] == "PUT"
    path = signed["upload_url"].replace("http://testserver", "")
    assert client.put(path, content=b"voice").status_code == 204
    assert client.put(path.replace("sig=", "sig=0"), content=b"x").status_code == 403
    assert client.get("/uploads/object", params={"key": signed["key"]}, headers=s.headers).content == b"voice"
    assert client.get("/uploads/object", params={"key": signed["key"]}, headers=people["teacher"].headers).status_code == 200
    assert client.get("/uploads/object", params={"key": signed["key"]}, headers=people["outsider"].headers).status_code == 403
    assert client.post("/uploads/sign", json={"kind": "audio", "ext": "exe", "content_type": "x"},
                       headers=s.headers).json()["error"]["code"] == "invalid_file_type"


class FailingAsr:
    name, configured = "bhashini", True

    def transcribe(self, audio, filename, lang):
        raise RuntimeError("down")


class WorkingAsr:
    name, configured = "whisper", True

    def transcribe(self, audio, filename, lang):
        return f" {lang}:{len(audio)} "


def test_speech_fallback_chain_and_unavailable(client, app, people):
    h = people["student"].headers
    app.state.providers.asr = [FailingAsr(), WorkingAsr()]
    r = client.post("/speech/asr", params={"lang": "mr"}, files={"file": ("a.wav", b"1234", "audio/wav")}, headers=h)
    assert r.json() == {"text": "mr:4", "provider": "whisper"}
    app.state.providers.asr = [FailingAsr()]
    r = client.post("/speech/asr", files={"file": ("a.wav", b"1234", "audio/wav")}, headers=h)
    assert r.status_code == 503 and r.json()["error"]["code"] == "provider_unavailable"
    assert client.post("/speech/tts", json={"text": "namaste"}, headers=h).status_code == 503


def test_beckn_search_returns_catalog(client, people, catalog):
    client.post("/listings", json={"type": "internship", "title": "Design intern", "district": "Pune"},
                headers=people["partner"].headers)
    body = client.post("/beckn/search", json={"context": {"action": "search", "domain": "skills"},
                                              "message": {"intent": {"item": {"descriptor": {"name": "design"}}}}}).json()
    assert body["message"]["ack"]["status"] == "ACK"
    providers = body["on_search"]["message"]["catalog"]["providers"]
    assert [i["descriptor"]["name"] for i in providers[0]["items"]] == ["Design intern"]
    assert [i["id"] for i in providers[1]["items"]] == ["c_design"]
    assert client.post("/beckn/search", json={"context": {"action": "select"}}).json()["message"]["ack"]["status"] == "NACK"
    assert client.post("/beckn/on_search", json={"context": {}, "message": {}}).json()["message"]["ack"]["status"] == "ACK"
