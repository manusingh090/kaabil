"""The words of every in-app alert, per language, and the screen a tap on it opens.

A notification is stored as `text_key` + `values` (see `models/notifications.py`); the words are written
here when the person reads it, in their language. Texts are written by hand (no translation call) and use
the respectful, gender-neutral "you" (आप / तुम्ही), like Kaabil's chat replies.

Scheme names, people's names, group names and openings are put in as they are, never translated (the
glossary lock). Mission titles are the catalogue's own `LocalText`: the service looks them up by
`mission_id` and passes them in as `mission`.
"""

from __future__ import annotations

from collections.abc import Mapping
from string import Formatter
from typing import Literal

from pydantic import Field

from kaabil.shared.common import Lang, Model

TEXTS: Mapping[str, Mapping[Lang, str]] = {
    "job.interest": {
        "en": "{name} ({studies}, {place}) wants your job: {role}. Skills: {skills}. Open Kaabil to accept.",
        "hi": "{name} ({studies}, {place}) आपका काम करना चाहते हैं: {role}। हुनर: {skills}। "
        "स्वीकार करने के लिए Kaabil खोलिए।",
        "mr": "{name} ({studies}, {place}) यांना तुमचे काम करायचे आहे: {role}. कौशल्ये: {skills}. "
        "स्वीकारण्यासाठी Kaabil उघडा.",
    },
    "job.accepted": {
        "en": "{employer} accepted you for {role}. Call them: {phone}.",
        "hi": "{employer} ने आपको {role} के लिए चुना है। उन्हें फ़ोन कीजिए: {phone}।",
        "mr": "{employer} यांनी तुम्हाला {role} साठी निवडले आहे. त्यांना फोन करा: {phone}.",
    },
    "job.declined": {
        "en": "{employer} is not taking you for {role} this time. Look at other jobs in Village Missions.",
        "hi": "{employer} इस बार {role} के लिए आपको नहीं ले रहे। Village Missions में दूसरे काम देखिए।",
        "mr": "{employer} या वेळी {role} साठी तुम्हाला घेत नाहीत. Village Missions मध्ये इतर कामे पाहा.",
    },
    "job.proof": {
        "en": "{name} sent a photo of the work for {role}. Proof Checker: {summary}. Open Kaabil to confirm.",
        "hi": "{name} ने {role} के काम की फ़ोटो भेजी है। प्रूफ़ चेकर: {summary}। पुष्टि के लिए Kaabil खोलिए।",
        "mr": "{name} यांनी {role} च्या कामाचा फोटो पाठवला आहे. प्रूफ चेकर: {summary}. पुष्टीसाठी Kaabil उघडा.",
    },
    "job.confirmed": {
        "en": "{employer} confirmed your work: {role}. It is now a Proof of Skill on your Kaabil Card.",
        "hi": "{employer} ने आपके काम की पुष्टि की: {role}। अब यह आपके Kaabil Card पर हुनर का सबूत है।",
        "mr": "{employer} यांनी तुमच्या कामाची पुष्टी केली: {role}. आता हा तुमच्या Kaabil Card वर कौशल्याचा पुरावा आहे.",
    },
    "job.redo": {
        "en": "{employer} asked for a new photo for {role}: {note}",
        "hi": "{employer} ने {role} के लिए नई फ़ोटो माँगी है: {note}",
        "mr": "{employer} यांनी {role} साठी नवीन फोटो मागितला आहे: {note}",
    },
    "tip.know_me": {
        "en": "Welcome to Kaabil. Start with Know me: tell us about your day and get your Kaabil Card.",
        "hi": "Kaabil में आपका स्वागत है। Know me से शुरू कीजिए: अपने दिन के बारे में बताइए और अपना Kaabil Card पाइए।",
        "mr": "Kaabil मध्ये तुमचे स्वागत आहे. Know me पासून सुरुवात करा: "
        "तुमच्या दिवसाबद्दल सांगा आणि तुमचे Kaabil Card मिळवा.",
    },
    "tip.find_money": {
        "en": "Scholarship season is open. Open Find money to see which scholarships you can get.",
        "hi": "छात्रवृत्ति का समय चल रहा है। Find money खोलिए और देखिए कि आपको कौन-सी छात्रवृत्तियाँ मिल सकती हैं।",
        "mr": "शिष्यवृत्तीचा काळ सुरू आहे. तुम्हाला कोणत्या शिष्यवृत्ती मिळू शकतात ते पाहण्यासाठी Find money उघडा.",
    },
    "deadline.days_left": {
        "en": "{scheme} closes in {days} days, on {closes_on}. Apply before then.",
        "hi": "{scheme} के लिए आवेदन {days} दिन में, {closes_on} को बंद होगा। उससे पहले आवेदन कीजिए।",
        "mr": "{scheme} साठी अर्ज {days} दिवसांत, {closes_on} रोजी बंद होईल. त्याआधी अर्ज करा.",
    },
    "deadline.tomorrow": {
        "en": "{scheme} closes tomorrow, {closes_on}. Apply today.",
        "hi": "{scheme} के लिए आवेदन कल, {closes_on} को बंद होगा। आज ही आवेदन कीजिए।",
        "mr": "{scheme} साठी अर्ज उद्या, {closes_on} रोजी बंद होईल. आजच अर्ज करा.",
    },
    "deadline.today": {
        "en": "Last day: {scheme} closes today. Apply now.",
        "hi": "आखिरी दिन: {scheme} के लिए आवेदन आज बंद होगा। अभी आवेदन कीजिए।",
        "mr": "शेवटचा दिवस: {scheme} साठी अर्ज आज बंद होईल. आत्ताच अर्ज करा.",
    },
    "mission.new": {
        "en": "New Village Mission in your area: {mission}. It pays ₹{pay}.",
        "hi": "आपके इलाके में नया Village Mission: {mission}। इसके लिए ₹{pay} मिलेंगे।",
        "mr": "तुमच्या भागात नवीन Village Mission: {mission}. यासाठी ₹{pay} मिळतील.",
    },
    "mentor.new_message": {
        "en": "{name} wrote in {chat}.",
        "hi": "{name} ने {chat} में संदेश भेजा।",
        "mr": "{name} यांनी {chat} मध्ये संदेश पाठवला.",
    },
    "mentor.new_direct_message": {
        "en": "{name} sent you a message.",
        "hi": "{name} ने आपको संदेश भेजा।",
        "mr": "{name} यांनी तुम्हाला संदेश पाठवला.",
    },
    "mentor.joined": {
        "en": "New member in {cohort}: {name}.",
        "hi": "{cohort} में नया सदस्य: {name}।",
        "mr": "{cohort} मध्ये नवीन सदस्य: {name}.",
    },
    "mentor.join_request": {
        "en": "Request to join {cohort}: {name}.",
        "hi": "{cohort} में जुड़ने का अनुरोध: {name}।",
        "mr": "{cohort} मध्ये सामील होण्याची विनंती: {name}.",
    },
    "mentor.you_are_in": {
        "en": "You are now in {cohort}. Say hello to the group.",
        "hi": "अब आप {cohort} में हैं। समूह को नमस्ते कहिए।",
        "mr": "आता तुम्ही {cohort} मध्ये आहात. गटाला नमस्कार करा.",
    },
    "mentor.endorsed": {
        "en": "{name} vouched for your skill: {skill}.",
        "hi": "{name} ने आपके इस कौशल की पुष्टि की: {skill}।",
        "mr": "{name} यांनी तुमच्या या कौशल्याची खात्री दिली: {skill}.",
    },
    "mentor.referred": {
        "en": "Your mentor referred you for {opening}.",
        "hi": "आपके मेंटर ने आपको {opening} के लिए सुझाया है।",
        "mr": "तुमच्या मेंटरनी {opening} साठी तुमची शिफारस केली आहे.",
    },
    # To the mentor about one of their mentees (they took over from the class teacher on 2026-11-28).
    "mentor.distress": {
        "en": "{name} sounded upset while talking to Kaabil. Please check on them.",
        "hi": "Kaabil से बात करते समय {name} परेशान लगे। कृपया उनका हाल पूछिए।",
        "mr": "Kaabil शी बोलताना {name} अस्वस्थ वाटले. कृपया त्यांची चौकशी करा.",
    },
    "mentor.eligibility_check": {
        "en": "{name}'s scholarship check needs you: the rules and the AI differ.",
        "hi": "{name} की छात्रवृत्ति जाँच में आपकी ज़रूरत है: नियम और AI अलग कह रहे हैं।",
        "mr": "{name} यांच्या शिष्यवृत्ती तपासणीत तुमची गरज आहे: नियम आणि AI वेगळे सांगतात.",
    },
    "mentor.mission_to_sign": {
        "en": "{name} sent a photo for {mission}. Please check it.",
        "hi": "{name} ने {mission} का फ़ोटो भेजा है। कृपया उसे जाँचिए।",
        "mr": "{name} यांनी {mission} चा फोटो पाठवला आहे. कृपया तो तपासा.",
    },
    "mission.approved": {
        "en": "Your mentor approved {mission}. ₹{pay} is yours, and it is on your Kaabil Card.",
        "hi": "आपके मेंटर ने {mission} मंज़ूर किया। ₹{pay} आपके हैं, और यह आपके Kaabil Card पर है।",
        "mr": "तुमच्या मेंटरनी {mission} मंजूर केले. ₹{pay} तुमचे आहेत, आणि हे तुमच्या Kaabil Card वर आहे.",
    },
    "mission.redo": {
        "en": "Your mentor asked for a new photo for {mission}: {note}",
        "hi": "आपके मेंटर ने {mission} के लिए नया फ़ोटो माँगा है: {note}",
        "mr": "तुमच्या मेंटरनी {mission} साठी नवीन फोटो मागितला आहे: {note}",
    },
    "module.sold": {
        "en": "{name} bought your module {module}. You earn ₹{pay}.",
        "hi": "{name} ने आपका मॉड्यूल {module} खरीदा। आपको ₹{pay} मिलेंगे।",
        "mr": "{name} यांनी तुमचे मॉड्यूल {module} घेतले. तुम्हाला ₹{pay} मिळतील.",
    },
}

FALLBACK: Mapping[Lang, str] = {
    "en": "You have a new alert.",
    "hi": "आपके लिए एक नई सूचना है।",
    "mr": "तुमच्यासाठी एक नवीन सूचना आहे.",
}
"""Shown for a text_key with no text here, or values missing a placeholder: never a broken sentence."""


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(template) if name}


def render(text_key: str, values: Mapping[str, str | int], lang: Lang) -> str:
    """The alert's words in `lang` (English when the language has no text)."""
    texts = TEXTS.get(text_key)
    if texts is None:
        return FALLBACK[lang]
    template = texts.get(lang) or texts["en"]
    if not placeholders(template) <= set(values):
        return FALLBACK[lang]
    return template.format_map({k: str(v) for k, v in values.items()})


Screen = Literal[
    "scheme",
    "mission",
    "conversation",
    "cohort",
    "card",
    "mentors",
    "know_me",
    "money",
    "job",
    "student",
    "missions_to_sign",
    "modules",
]


class NotificationTarget(Model):
    """What a tap on the alert opens in the app."""

    screen: Screen
    id: str | None = Field(None, max_length=128, description="Which scheme, mission, chat or cohort")


def target_for(kind: str, values: Mapping[str, str | int]) -> NotificationTarget | None:
    """Worked out in code from what the alert is about; None when it opens nothing."""

    def value(name: str) -> str | None:
        found = values.get(name)
        return str(found) if found is not None else None

    if kind == "job" and value("job_id"):
        return NotificationTarget(screen="job", id=value("job_id"))
    if kind == "tip" and value("screen") in {"know_me", "money"}:
        return NotificationTarget(screen="know_me" if value("screen") == "know_me" else "money")
    if kind == "deadline" and value("scheme_id"):
        return NotificationTarget(screen="scheme", id=value("scheme_id"))
    if kind == "mission" and value("mission_id"):
        return NotificationTarget(screen="mission", id=value("mission_id"))
    if kind == "mentor_reply" and value("conversation_id"):
        return NotificationTarget(screen="conversation", id=value("conversation_id"))
    if kind == "cohort_join" and value("cohort_id"):
        return NotificationTarget(screen="cohort", id=value("cohort_id"))
    if kind == "endorsement":
        return NotificationTarget(screen="card")
    if kind == "referral":
        return NotificationTarget(screen="mentors")
    if kind in ("distress", "eligibility_check") and value("student_id"):
        return NotificationTarget(screen="student", id=value("student_id"))
    if kind == "mission_to_sign":
        return NotificationTarget(screen="missions_to_sign", id=value("task_id"))
    if kind == "mission_decided" and value("mission_id"):
        return NotificationTarget(screen="mission", id=value("mission_id"))
    if kind == "module_sale":
        return NotificationTarget(screen="modules", id=value("module_id"))
    return None
