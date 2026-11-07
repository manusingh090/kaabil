"""Pure-function units: scoring, grounding, PII, skill tagger, VC signing, embeddings, LLM wrapper."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.models import LlmCache
from app.services import scoring
from app.services.embeddings import HashEmbedder
from app.services.grounding import FALLBACK_LINE, CitedSentence, GroundedAnswer, ground
from app.services.llm import LLMUnavailable, complete_json
from app.services.pii import strip_pii
from app.services.profiles import ProfileExtraction
from app.services.skill_tagger import tag_skills
from app.services.vc import CredentialSigner, build_vc
from tests.conftest import StubLLM


def career(cid, demand="medium", cost=None, months=None, migrate=False, w5=20000, emb=None):
    return SimpleNamespace(id=cid, demand_tag=demand, train_cost_inr=cost, train_months=months, needs_migration=migrate,
                           wage_5y_month_inr=w5, embedding=emb)


def test_reach_counts_failed_checks_and_ignores_missing_values():
    c = career("x", cost=50000, months=24, migrate=True)
    assert scoring.reach(c, {}) == 1.0
    assert scoring.reach(c, {"budget_inr": 10000}) == 0.5
    assert scoring.reach(c, {"budget_inr": 10000, "max_train_months": 12}) == 0.1
    assert scoring.reach(c, {"budget_inr": 10000, "max_train_months": 12, "can_migrate": False}) == 0.1
    assert scoring.reach(career("y"), {"budget_inr": 0}) == 1.0


def test_score_weights_and_wage_cap():
    s = scoring.score(career("x", demand="high", w5=80000, emb=[1, 0]), [1, 0], {})
    assert s.total == pytest.approx(0.40 + 0.25 + 0.20 + 0.15)
    assert scoring.cosine([1, 0], [0, 1]) == 0 and scoring.cosine([], [1]) == 0 and scoring.cosine([1], [1, 2]) == 0


def test_wildcards_exclude_fits_interests_and_common():
    cs = [career(f"c{i}", demand="low", emb=[1, i / 10]) for i in range(6)] + [
        career("hot", demand="high", w5=60000, emb=[0, 1]), career("common", demand="high", w5=60000, emb=[0, 1]),
        career("liked", demand="high", w5=60000, emb=[0, 1])]
    fits, wild = scoring.recommend(cs, [1, 0], {}, interest_ids=["liked"], common_ids=["common"])
    assert len(fits) == 3 and all(f.career.id.startswith("c") for f in fits)
    ids = [w.career.id for w in wild]
    assert ids[0] == "hot" and "common" not in ids and "liked" not in ids and not set(ids) & {f.career.id for f in fits}


def test_ground_drops_uncited_and_unknown_ids():
    answer = GroundedAnswer(sentences=[CitedSentence(text="ok", cites=["a"]), CitedSentence(text="no cite"),
                                       CitedSentence(text="bad", cites=["a", "zzz"]), CitedSentence(text=" ", cites=["a"])])
    kept, fallback = ground(answer, {"a"})
    assert [s.text for s in kept] == ["ok"] and not fallback
    kept, fallback = ground(GroundedAnswer(sentences=[CitedSentence(text="x", cites=["q"])]), {"a"}, "hi")
    assert fallback and kept[0].text == FALLBACK_LINE["hi"] == "Abhi pata nahi, apne teacher se poochhte hain."


def test_strip_pii():
    text = "Call 98765 43210 or +91-9876543210, aadhaar 1234 5678 9012, mail me@x.in. Class 10, Rs 350000."
    out = strip_pii(text)
    assert "98765" not in out and "1234 5678" not in out and "me@x.in" not in out
    assert out.count("[phone]") == 2 and "[id-number]" in out and "[email]" in out
    assert "Class 10, Rs 350000." in out


def test_skill_tagger_matches_whole_words_in_hindi_and_english():
    skills = [SimpleNamespace(id="stitching", name_en="stitching", name_hi="सिलाई", name_mr="", synonyms=["silai"]),
              SimpleNamespace(id="art", name_en="art", name_hi="", name_mr="", synonyms=[])]
    found = tag_skills("Main roz silai karti hoon. I want to start a shop.", skills)
    assert found == [{"skill_id": "stitching", "quote": "Main roz silai karti hoon.", "confidence": 0.5}]
    assert tag_skills("मैं सिलाई करती हूँ।", skills)[0]["quote"] == "मैं सिलाई करती हूँ।"


def test_vc_sign_verify_and_tamper():
    signer = CredentialSigner(b"\x01" * 32, "did:web:test")
    vc = build_vc(credential_id="c1", issuer=signer.issuer, subject_id="u1", subject_name="Pooja", skill_id="s",
                  skill_name="stitching", evidence={"m": 1}, issued_at=datetime(2026, 11, 7, tzinfo=timezone.utc))
    sig = signer.sign(vc)
    assert signer.verify(vc, sig)
    tampered = {**vc, "credentialSubject": {**vc["credentialSubject"], "name": "Poojb"}}
    assert not signer.verify(tampered, sig)
    assert not signer.verify(vc, sig[:-2] + ("A" if sig[-2] != "A" else "B") + sig[-1])
    assert not signer.verify(vc, "not-base64!")


def test_hash_embedder_is_normalized_and_deterministic():
    e = HashEmbedder()
    a, b = e.embed(["silai kadhai design", "silai kadhai design"])
    assert a == b and abs(sum(x * x for x in a) - 1) < 1e-9 and len(a) == e.dim
    assert e.embed([""])[0] == [0.0] * e.dim


def test_complete_json_strips_pii_caches_and_retries(db):
    llm = StubLLM("not json", '{"skills": [], "interest_career_ids": ["x"]}')
    out = complete_json(llm, db, "profile", "my number is 9876543210", ProfileExtraction)
    assert out.interest_career_ids == ["x"]
    assert len(llm.prompts) == 2 and all("9876543210" not in p for p in llm.prompts)
    assert "invalid" in llm.prompts[1]
    complete_json(llm, db, "profile", "my number is 9876543210", ProfileExtraction)
    assert len(llm.prompts) == 2  # served from llm_cache
    assert db.query(LlmCache).count() == 1


def test_complete_json_gives_up_and_off_raises(db):
    with pytest.raises(LLMUnavailable):
        complete_json(StubLLM("nope"), db, "profile", "p", ProfileExtraction)
    with pytest.raises(LLMUnavailable):
        complete_json(None, db, "profile", "p", ProfileExtraction)
