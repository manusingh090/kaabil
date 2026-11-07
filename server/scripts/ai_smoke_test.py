"""End-to-end check of the AI and voice chain against a running server (docs/ai_setup.md, step 5).

Usage (from server/):
    python -m scripts.ai_smoke_test --api http://localhost:8000 [--audio clip.m4a] [--lang hi] [--otp 123456]

It signs in as a test student (dev OTP), then runs, timing each step:
    1. /speech/asr          speech to text            (only with --audio)
    2. /kahani/next         welcome + adaptive question (source: llm or question_bank)
    3. /profile/extract     Kaabil Card                (source: llm or offline_tagger); checks every quote is real
    4. /careers/recommend   3 fits + wildcards
    5. /future-self/ask     grounded answer            (source: llm or template)
It needs no extra packages beyond the server's own (httpx). Exit code 1 if a step fails outright.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

SAMPLE_STORY = {
    "hi": ("मुझे गणित अच्छा लगता है। स्कूल के बाद मैं भैया की दुकान पर मोबाइल ठीक करना देखती हूँ। "
           "घर पर बिजली का स्विच खराब हो जाए तो मैं ही ठीक करती हूँ। मुझे लोगों से बात करना भी पसंद है।"),
    "en": ("I like maths. After school I watch my brother repair mobile phones at his shop. "
           "When a switch breaks at home, I fix it myself. I also enjoy talking to people."),
}
TEST_PHONE = "+919099900001"


def _norm(text: str) -> str:
    return " ".join((text or "").casefold().split())


class Runner:
    def __init__(self, api: str) -> None:
        self.client = httpx.Client(base_url=api.rstrip("/"), timeout=180.0)
        self.failed = False

    def step(self, title: str, fn):
        print(f"\n=== {title}")
        start = time.perf_counter()
        try:
            result = fn()
        except httpx.HTTPStatusError as exc:
            self.failed = True
            print(f"FAILED  HTTP {exc.response.status_code}: {exc.response.text[:500]}")
            return None
        except httpx.HTTPError as exc:
            self.failed = True
            print(f"FAILED  {exc}")
            return None
        print(f"took {time.perf_counter() - start:.1f} s")
        return result

    def call(self, method: str, path: str, **kwargs):
        response = self.client.request(method, path, **kwargs)
        response.raise_for_status()
        return response.json()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--audio", type=Path, help="A Hindi or English clip under 30 s (wav, m4a, mp3, ogg)")
    parser.add_argument("--lang", choices=["hi", "en"], default="hi")
    parser.add_argument("--otp", default="123456", help="DEV_OTP_CODE of the server")
    parser.add_argument("--phone", default=TEST_PHONE)
    args = parser.parse_args()

    r = Runner(args.api)
    health = r.step("health", lambda: r.call("GET", "/health"))
    if health is None:
        sys.exit(1)

    def login():
        r.call("POST", "/auth/otp", json={"phone": args.phone})
        token = r.call("POST", "/auth/verify", json={"phone": args.phone, "code": args.otp, "role": "student",
                                                     "name": "Smoke Test", "lang": args.lang})
        r.client.headers["Authorization"] = f"Bearer {token['access_token']}"
        print(f"signed in as {token['user']['role']} (new account: {token['is_new']})")
        return token

    if r.step("sign in (dev OTP)", login) is None:
        sys.exit(1)

    story = SAMPLE_STORY[args.lang]
    if args.audio:
        def asr():
            with args.audio.open("rb") as fh:
                out = r.call("POST", f"/speech/asr?lang={args.lang}", files={"file": (args.audio.name, fh)})
            print(f"provider: {out['provider']}\ntext: {out['text']}")
            return out
        out = r.step("1. speech to text", asr)
        if out and out["text"].strip():
            story = out["text"].strip()
    else:
        print("\n=== 1. speech to text: skipped (no --audio); using the built-in sample story")

    def kahani():
        first = r.call("POST", "/kahani/next", data={"lang": args.lang, "history": "[]"})
        print(f"welcome ({first['source']}): {first['question']}")
        history = json.dumps([{"question": first["question"], "answer": ""}], ensure_ascii=False)
        nxt = r.call("POST", "/kahani/next", data={"lang": args.lang, "history": history, "answer_text": story})
        print(f"next question ({nxt['source']}, topic {nxt.get('topic')}): {nxt['question']}")
        print(f"missing topics: {nxt['missing_topics']}")
        return nxt
    kahani_out = r.step("2. Kahani adaptive question", kahani)

    def extract():
        profile = r.call("POST", "/profile/extract", json={"transcripts": [story], "lang": args.lang})
        print(f"source: {profile['source']}")
        bad = 0
        for s in profile["skills"]:
            real = _norm(s["quote"]) in _norm(story)
            bad += not real
            print(f"  - {s['name']} ({s['skill_id']})  quote {'OK ' if real else 'NOT IN STORY'}: {s['quote']}")
        if not profile["skills"]:
            print("  (no skills found)")
        if bad:
            r.failed = True
        return profile
    profile = r.step("3. Kaabil Card (profile extract)", extract)

    def recommend():
        out = r.call("GET", "/careers/recommend")
        for kind in ("fits", "wildcards"):
            print(f"{kind}:")
            for c in out[kind]:
                print(f"  - {c['title']} / {c['title_local']}  score {c['score']:.2f}  odds {c['odds']}  "
                      f"entry ₹{c['entry_wage_month_inr']}/month")
        return out
    careers = r.step("4. career suggestions", recommend)

    if careers and careers["fits"]:
        career_id = careers["fits"][0]["id"]
        question = "मैं कितना कमा सकती हूँ और कैसे शुरू करूँ?" if args.lang == "hi" else "How much can I earn and how do I start?"

        def future():
            out = r.call("POST", "/future-self/ask", json={"career_id": career_id, "question": question, "lang": args.lang})
            print(f"career: {career_id}  source: {out['source']}  fallback: {out['fallback']}")
            for s in out["sentences"]:
                print(f"  - {s['text']}   cites {s['cites']}")
            return out
        future_out = r.step("5. Future Self", future)
    else:
        future_out = None
        print("\n=== 5. Future Self: skipped (no career fits; is data/careers.csv loaded? run scripts.seed)")

    print("\n=== summary")
    print(f"Kahani question : {kahani_out['source'] if kahani_out else 'failed'}")
    print(f"Kaabil Card     : {profile['source'] if profile else 'failed'}")
    print(f"Future Self     : {future_out['source'] if future_out else 'failed or skipped'}")
    print("Real AI is on when these say 'llm'. Anything else means the fallback ran (see docs/ai_setup.md).")
    sys.exit(1 if r.failed else 0)


if __name__ == "__main__":
    main()
