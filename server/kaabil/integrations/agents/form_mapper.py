"""Fill any form: match each field of an uploaded form to a detail the student has.

The model sees only the form's field labels, names, types and options, never the student's data. It
answers with a detail key per field (from `DetailKey`) or nothing; code checks every answer. When the
model is off or fails, a keyword matcher does the same job less well, so a form can always be filled.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from typing import Literal, get_args

from pydantic import Field

from kaabil.integrations.openrouter import AgentApi, OpenRouterError
from kaabil.shared.common import Model
from kaabil.shared.forms import DETAILS, DetailKey, FieldMatch, FormFieldInfo

logger = logging.getLogger(__name__)

KEYS: tuple[str, ...] = get_args(DetailKey)
MAX_TOKENS = 4000
MatchedBy = Literal["ai", "keywords"]


class MatchItem(Model):
    field: int = Field(ge=0, description="The field's number from the list")
    key: DetailKey | None = Field(None, description="The detail this field asks for, or null")
    when: str | None = Field(
        None, max_length=60, description="Only for a checkbox: the detail value that ticks it"
    )


class FormMatchOut(Model):
    matches: list[MatchItem] = Field(default_factory=list, max_length=400)


SYSTEM = f"""You read the boxes of an Indian application form (scholarship, admission, scheme, office) and say
which personal detail each box asks for. You see only box labels, never anyone's data.

Detail keys you may use: {", ".join(KEYS)}.
- full_name: the applicant's whole name. first_name / last_name only when the form splits the name.
- father_name, mother_name, guardian_name: that person's name.
- today: the date the form is signed or filled. place: the place of signing.
- address: a full address box. village, district, state, pin_code: separate boxes.
- class_level: school class. course_name: the course or class name. college_name: institution name.
- family_income_inr_year: family or parents' yearly income.
- For a checkbox that stands for one option of a detail (a "Female" box, an "SC" box), give the key and `when`
  as one of: gender female/male/other; social_category general/sc/st/obc/ews.
- A radio group or list for gender or category: just the key, no `when`.

Answer null for a box that is for office use, a signature, a photo, a declaration tick, or anything not in the
list. Never guess: if unsure, null.
Return JSON: {{"matches": [{{"field": 0, "key": "full_name", "when": null}}]}}."""


def _describe(fields: Sequence[FormFieldInfo]) -> str:
    rows = []
    for i, f in enumerate(fields):
        row: dict[str, object] = {
            "field": i,
            "label": f.label,
            "name": f.name.rsplit(".", 1)[-1],
            "type": f.type,
        }
        if f.options:
            row["options"] = f.options[:20]
        rows.append(row)
    return json.dumps(rows, ensure_ascii=False)


def check_matches(fields: Sequence[FormFieldInfo], items: Sequence[MatchItem]) -> list[FieldMatch]:
    """Keep only answers that make sense: a real field, once; `when` only on checkboxes and only with a
    value the detail allows; no detail on a box that can only take a tick."""
    out: list[FieldMatch] = []
    seen: set[int] = set()
    for item in items:
        if item.key is None or item.field >= len(fields) or item.field in seen:
            continue
        field = fields[item.field]
        spec = DETAILS[item.key]
        when = item.when.strip().lower() if item.when else None
        if field.type == "checkbox":
            if not spec.choices or when not in spec.choices:
                continue
        else:
            when = None
        seen.add(item.field)
        out.append(FieldMatch(field=field.name, key=item.key, when=when))
    return out


async def match_fields(
    api: AgentApi | None, fields: Sequence[FormFieldInfo]
) -> tuple[list[FieldMatch], MatchedBy]:
    """The matches and who made them ("ai" or "keywords")."""
    if api is not None and fields:
        try:
            answer = await api.structured(SYSTEM, _describe(fields), FormMatchOut, max_tokens=MAX_TOKENS)
            return check_matches(fields, answer.matches), "ai"
        except (OpenRouterError, ValueError) as ex:
            logger.warning("Form field matching fell back to keywords: %s", ex)
    return keyword_matches(fields), "keywords"


# ------------------------------------------------------------------ keyword fallback

_WORDS: tuple[tuple[DetailKey, tuple[str, ...]], ...] = (
    ("father_name", ("father",)),
    ("mother_name", ("mother",)),
    ("guardian_name", ("guardian",)),
    ("account_holder_name", ("account holder",)),
    ("bank_account_number", ("account number", "account no", "a/c no", "bank account")),
    ("bank_ifsc", ("ifsc",)),
    ("bank_name", ("bank name", "name of bank", "branch")),
    ("first_name", ("first name", "given name")),
    ("last_name", ("last name", "surname", "family name")),
    ("college_name", ("college", "institution", "institute", "school", "university")),
    (
        "full_name",
        ("name of applicant", "applicant name", "name of the applicant", "student name", "full name"),
    ),
    ("date_of_birth", ("birth", "dob", "d.o.b")),
    ("age", ("age",)),
    ("gender", ("gender", "sex")),
    ("social_category", ("category", "caste")),
    ("nationality", ("nationality",)),
    ("phone", ("mobile", "phone", "contact no")),
    ("email", ("email", "e-mail")),
    ("pin_code", ("pin", "pincode", "postal code")),
    ("district", ("district",)),
    ("state", ("state",)),
    ("village", ("village", "town", "city")),
    ("address", ("address",)),
    ("aadhaar_number", ("aadhaar", "aadhar", "uid")),
    ("roll_number", ("roll", "enrolment", "enrollment", "registration no")),
    ("year_of_study", ("year of study", "current year", "semester")),
    ("course_name", ("course", "programme", "program", "stream")),
    ("class_level", ("class", "standard")),
    ("last_exam_percent", ("percentage", "percent", "marks obtained", "%")),
    ("family_income_inr_year", ("income",)),
    ("place", ("place",)),
    ("today", ("date",)),
)
_SKIP = ("office use", "signature", "photo", "declare", "declaration", "official")


def keyword_matches(fields: Sequence[FormFieldInfo]) -> list[FieldMatch]:
    out: list[FieldMatch] = []
    for field in fields:
        text = (
            " ".join([field.label, re.sub(r"([a-z])([A-Z])", r"\1 \2", field.name.rsplit(".", 1)[-1])])
            .lower()
            .replace("_", " ")
        )
        if any(word in text for word in _SKIP):
            continue
        for key, words in _WORDS:
            if any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text) for w in words):
                if field.type == "checkbox":
                    break  # a lone tick box: the student decides in the preview
                out.append(FieldMatch(field=field.name, key=key))
                break
        else:
            if re.search(r"(?<![a-z])name(?![a-z])", text) and field.type == "text":
                out.append(FieldMatch(field=field.name, key="full_name"))
    return out
