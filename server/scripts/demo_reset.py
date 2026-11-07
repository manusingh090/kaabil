"""Reset the database to the start state of a demo beat (docs/demo_script.md).

Usage (from server/):  python -m scripts.demo_reset --beat N     (N = 1..10)

Drops and recreates every table, reseeds data/ plus the demo district, then replays the server-side state that the
beats before N would have created. Refuses to run with ENV=prod.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import Base, make_engine
from app.models import Mentor, Mission, Module, Skill
from app.providers import build_providers
from app.services import door_openers, missions, modules, profiles
from app.services.users import find_by_phone
from scripts.seed import MENTOR_PHONE, PANCHAYAT_PHONE, POOJA_PHONE, TEACHER_PHONE, seed

POOJA_STORY = [
    "Main roz maa ke saath silai karti hoon aur kapdon par kadhai ke naye design banati hoon.",
    "School mein maine rangoli competition jeeta tha aur sabko colours chunne mein madad ki.",
    "Gaon ke mele mein maine dukaan ka hisaab rakha aur graahakon se baat ki.",
]
POOJA_FACTS = {"class": 10, "school_type": "government", "family_income": 180000, "gender": "female", "category": "OBC"}
LESSON = ("Aaj hum paani bachane ke tareeke seekhenge. Baarish ka paani chhat se tank mein jama kar sakte hain. "
          "Tapak sinchai se khet mein kam paani lagta hai. Nal band rakhna sabse aasaan aadat hai. "
          "Gaon ke talaab ki safai sab milkar karein. Paani ki har boond keemti hai.")


def reset(beat: int) -> dict:
    settings = get_settings()
    if settings.env == "prod":
        raise SystemExit("demo_reset refuses to run with ENV=prod")
    providers = build_providers(settings)
    engine = make_engine(settings.database_url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    log: dict = {"beat": beat}
    with Session(engine) as db:
        log["seed"] = seed(db, settings, providers, demo=True)
        pooja = find_by_phone(db, POOJA_PHONE, settings)
        teacher = find_by_phone(db, TEACHER_PHONE, settings)
        panchayat = find_by_phone(db, PANCHAYAT_PHONE, settings)
        skill = db.scalar(select(Skill).order_by(Skill.id).limit(1))

        if beat >= 2:  # Know me done: profile from Pooja's stories
            profile = profiles.extract_profile(db, providers, pooja.id, POOJA_STORY, "hi")
            profiles.merge_facts(profile, POOJA_FACTS)
        if beat >= 6:  # Gaon Mission posted (beat 5); the attempt syncs during beat 6
            db.add(Mission(posted_by=panchayat.id, title="Photograph the village water tank and record its condition",
                           steps=["Photo of the tank", "Photo of the outlet", "Voice note on leaks"],
                           skill_id=skill.id if skill else None, pay_inr=150, district="Pune"))
            db.flush()
        if beat >= 7:  # teacher approved during beat 6
            mission = db.scalar(select(Mission).limit(1))
            attempt = missions.create_attempt(
                db, mission.id, pooja, attempt_id=None, transcript="Tank ke neeche se paani tapak raha hai.",
                photo_keys=[f"photo/{pooja.id}/demo-1.jpg", f"photo/{pooja.id}/demo-2.jpg", f"photo/{pooja.id}/demo-3.jpg"],
                audio_key=None)
            missions.review_attempt(db, providers, teacher, attempt.id, True, "Well done")
        if beat >= 8:  # cousin invited, verified and opted in on WhatsApp
            mentor, _thread = door_openers.invite_mentor(db, settings, teacher, phone=MENTOR_PHONE, name="Ravi (cousin)",
                                                        workplace="Textile unit, Bhiwandi", city="Bhiwandi",
                                                        student_id=pooja.id)
            mentor_row = db.get(Mentor, mentor.user_id)
            mentor_row.verified_at = mentor_row.whatsapp_opt_in_at = datetime.now(timezone.utc) - timedelta(hours=1)
            mentor_row.verified_by = "otp"
        if beat >= 10:  # teacher module published and bought
            module = Module(teacher_id=teacher.id, title="Paani bachao: 5 minute lesson", lang="hi", price_inr=19,
                            transcript=LESSON, status="draft")
            db.add(module)
            db.commit()
            modules.process_module(lambda: Session(engine), providers, module.id)
            db.refresh(module)
            module.status = "published"
            db.flush()
            modules.buy(db, providers, module, pooja)
        db.commit()
    log["pooja_phone"], log["teacher_phone"], log["otp"] = POOJA_PHONE, TEACHER_PHONE, settings.dev_otp_code
    return log


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--beat", type=int, required=True, choices=range(1, 11))
    print(reset(parser.parse_args().beat))


if __name__ == "__main__":
    main()
