"""Fill any form: the details a form can ask for, a form's fields, and how a field is matched to a detail.

A student uploads a blank fillable PDF. Code reads its fields; a model sees only the field names and
labels (never the student's data) and matches each field to one `DetailKey`; code fills the values.
English forms only for now (decided 2026-11-28 for the demo); Hindi and Marathi need text shaping.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from kaabil.shared.common import Model

DetailKey = Literal[
    "full_name",
    "first_name",
    "last_name",
    "father_name",
    "mother_name",
    "guardian_name",
    "date_of_birth",
    "age",
    "gender",
    "social_category",
    "nationality",
    "phone",
    "email",
    "address",
    "village",
    "district",
    "state",
    "pin_code",
    "aadhaar_number",
    "bank_account_number",
    "bank_ifsc",
    "bank_name",
    "account_holder_name",
    "college_name",
    "course_name",
    "year_of_study",
    "roll_number",
    "class_level",
    "last_exam_percent",
    "family_income_inr_year",
    "today",
    "place",
]
"""Every detail a form field can be matched to. Add a key here (and to DETAILS) before a form can use it."""

DetailKind = Literal["text", "date", "number", "phone", "email", "pin", "choice"]


class DetailSpec(Model):
    question: str = Field(max_length=160, description="What Kaabil asks when the detail is missing")
    kind: DetailKind = "text"
    choices: tuple[str, ...] = ()
    derived: bool = Field(False, description="Worked out by code (today's date, first name); never asked")


DETAILS: dict[DetailKey, DetailSpec] = {
    "full_name": DetailSpec(question="What is your full name, as on your marksheet?"),
    "first_name": DetailSpec(question="What is your first name?", derived=True),
    "last_name": DetailSpec(question="What is your surname (last name)?", derived=True),
    "father_name": DetailSpec(question="What is your father's full name?"),
    "mother_name": DetailSpec(question="What is your mother's full name?"),
    "guardian_name": DetailSpec(question="What is your guardian's full name?"),
    "date_of_birth": DetailSpec(question="What is your date of birth? (DD/MM/YYYY)", kind="date"),
    "age": DetailSpec(question="How old are you?", kind="number"),
    "gender": DetailSpec(question="What is your gender?", kind="choice", choices=("female", "male", "other")),
    "social_category": DetailSpec(
        question="What is your category?", kind="choice", choices=("general", "sc", "st", "obc", "ews")
    ),
    "nationality": DetailSpec(question="What is your nationality?"),
    "phone": DetailSpec(question="What is your mobile number?", kind="phone"),
    "email": DetailSpec(question="What is your email address?", kind="email"),
    "address": DetailSpec(question="What is your full home address?"),
    "village": DetailSpec(question="Which village or town do you live in?"),
    "district": DetailSpec(question="Which district do you live in?"),
    "state": DetailSpec(question="Which state do you live in?"),
    "pin_code": DetailSpec(question="What is your PIN code?", kind="pin"),
    "aadhaar_number": DetailSpec(question="What is your Aadhaar number?", kind="number"),
    "bank_account_number": DetailSpec(question="What is your bank account number?", kind="number"),
    "bank_ifsc": DetailSpec(question="What is your bank's IFSC code?"),
    "bank_name": DetailSpec(question="What is the name of your bank and branch?"),
    "account_holder_name": DetailSpec(question="Whose name is the bank account in?"),
    "college_name": DetailSpec(question="What is the name of your college, school or ITI?"),
    "course_name": DetailSpec(question="Which course or class are you in?"),
    "year_of_study": DetailSpec(question="Which year of the course are you in?", kind="number"),
    "roll_number": DetailSpec(question="What is your roll number or enrolment number?"),
    "class_level": DetailSpec(question="Which class are you in?", kind="number"),
    "last_exam_percent": DetailSpec(question="What percentage did you get in your last exam?", kind="number"),
    "family_income_inr_year": DetailSpec(
        question="What is your family's total income in a year, in rupees?", kind="number"
    ),
    "today": DetailSpec(question="Today's date", kind="date", derived=True),
    "place": DetailSpec(question="Which place are you filling this form from?"),
}

FieldType = Literal["text", "checkbox", "radio", "choice"]


class FormFieldInfo(Model):
    """One field of the uploaded PDF, as code read it."""

    name: str = Field(min_length=1, max_length=300, description="The PDF field's full name")
    label: str = Field(max_length=300, description="Its tooltip, or the name made readable")
    type: FieldType
    options: list[str] = Field(
        default_factory=list, max_length=60, description="Checkbox, radio or list values"
    )
    max_length: int | None = Field(None, ge=1)
    page: int = Field(ge=1)
    required: bool = False


class FieldMatch(Model):
    """A field matched to a detail. For a checkbox or one option of a radio group, `when` is the detail's
    value that ticks it (a "Female" checkbox: key gender, when female)."""

    field: str = Field(min_length=1, max_length=300)
    key: DetailKey
    when: str | None = Field(None, max_length=60)


class BoxValue(Model):
    """A value the student set for one box in the preview. Stored as a list, not a map: PDF field
    names often contain dots ("form1[0].page1.name"), which do not belong in MongoDB keys."""

    field: str = Field(min_length=1, max_length=300)
    value: str | bool


DocumentType = Literal["marksheet", "income", "caste", "domicile", "bank", "photo", "aadhaar", "id", "other"]
