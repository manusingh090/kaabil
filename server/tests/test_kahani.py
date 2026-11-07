"""POST /kahani/next: adaptive questions (AI), backup question bank, sensitive-topic guard (docs/ai_voice_plan.md)."""
import io
import json
import zipfile

from app.services.kahani import TOPICS, _valid_question, question_bank, welcome_question
from tests.conftest import StubLLM


def ask(client, person, lang="hi", history=(), answer_text=None, files=None):
    data = {"lang": lang, "history": json.dumps(list(history))}
    if answer_text is not None:
        data["answer_text"] = answer_text
    return client.post("/kahani/next", data=data, files=files, headers=person.headers)


def test_bank_is_complete_and_never_sensitive():
    bank = question_bank()
    assert set(bank) == {"hi", "en"}
    for lang in bank:
        assert set(bank[lang]) == set(TOPICS)
        assert all(_valid_question(q) for qs in bank[lang].values() for q in qs)
    assert not _valid_question("Aapke ghar ki income kitni hai?")
    assert not _valid_question("आपकी जाति क्या है?")
    assert _valid_question("आप मेले में कब आया करते थे?")  # "आया" must not trip the "आय" (income) filter


def test_welcome_then_bank_progression(client, people, catalog):
    s = people["student"]
    first = ask(client, s).json()
    assert (first["question"], first["topic"], first["done"], first["source"]) == (welcome_question("hi"), "interests", False, "question_bank")
    nxt = ask(client, s, history=[{"question": first["question"], "answer": ""}],
              answer_text="Main roz silai karti hoon aur kadhai ke design banati hoon.").json()
    assert nxt["transcript"].startswith("Main roz silai") and nxt["topic"] == "strengths"
    assert nxt["question"] in question_bank()["hi"]["strengths"]
    assert nxt["missing_topics"] == ["strengths", "subjects", "family_work", "place", "hopes"]
    assert {sk["skill_id"] for sk in nxt["known"]["skills"]} == {"stitching", "design"}


def test_done_when_checklist_covered(client, people, catalog):
    bank = question_bank()["en"]
    history = [{"question": bank[t][0], "answer": f"My answer about {t}."} for t in TOPICS[:-1]]
    history.append({"question": bank["hopes"][0], "answer": ""})
    out = ask(client, people["student"], lang="en", history=history, answer_text="I want to open a tailoring shop.").json()
    assert out["done"] is True and out["question"] is None and out["missing_topics"] == []


def test_llm_writes_adaptive_question_and_facts_are_filtered(client, app, people, catalog):
    app.state.providers.llm = llm = StubLLM(json.dumps({
        "question": "मोबाइल में क्या ठीक होते देखा है?", "topic": "strengths", "done": False,
        "covered_topics": ["interests"], "facts": {"interests": "mobile repair", "income": "low", "place": "Velhe"}}))
    out = ask(client, people["student"], history=[{"question": welcome_question("hi"), "answer": ""}],
              answer_text="मुझे मोबाइल ठीक करना देखना अच्छा लगता है, मेरा नंबर 9876543210 है").json()
    assert out["source"] == "llm" and out["question"] == "मोबाइल में क्या ठीक होते देखा है?" and out["topic"] == "strengths"
    assert out["known"]["facts"] == {"interests": "mobile repair", "place": "Velhe"}
    assert "9876543210" not in llm.prompts[0]


def test_llm_sensitive_or_off_checklist_question_falls_back(client, app, people, catalog):
    app.state.providers.llm = StubLLM(json.dumps({"question": "Aapke ghar ki income kitni hai?", "topic": "family_work",
                                                  "done": False, "covered_topics": ["interests"], "facts": {}}))
    out = ask(client, people["student"], history=[{"question": welcome_question("hi"), "answer": ""}],
              answer_text="Mujhe cricket pasand hai").json()
    assert out["source"] == "question_bank" and out["topic"] == "strengths" and "income" not in out["question"]


class EchoAsr:
    name, configured = "local", True

    def transcribe(self, audio, filename, lang):
        return audio.decode()


def test_audio_answer_is_transcribed_and_errors(client, app, people, catalog):
    app.state.providers.asr = [EchoAsr()]
    s = people["student"]
    out = ask(client, s, history=[{"question": welcome_question("hi"), "answer": ""}],
              files={"audio": ("a.m4a", b"main silai karti hoon", "audio/mp4")}).json()
    assert out["transcript"] == "main silai karti hoon"
    bad =client.post("/kahani/next", data={"lang": "hi", "history": "{oops"}, headers=s.headers)
    assert bad.json()["error"]["code"] == "invalid_history"
    none = ask(client, s, history=[{"question": "q", "answer": "a"}])
    assert none.json()["error"]["code"] == "no_answer"
    assert ask(client, people["teacher"]).status_code == 403
    assert client.post("/kahani/next", data={"lang": "mr"}, headers=s.headers).status_code == 422


def test_question_bank_ships_in_content_pack(client, people):
    zf = zipfile.ZipFile(io.BytesIO(client.get("/content-pack", headers=people["student"].headers).content))
    bank = json.loads(zf.read("prompts/kahani_questions.json"))
    assert bank["hi"]["interests"][0] == welcome_question("hi")
