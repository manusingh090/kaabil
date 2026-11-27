"""Fill any form: reading and filling PDFs, matching boxes, answers, and the API end to end."""

from __future__ import annotations

import asyncio
import io
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject

from kaabil.core.config import Settings
from kaabil.core.http import ApiError
from kaabil.integrations.agents.form_mapper import (
    FormMatchOut,
    MatchItem,
    check_matches,
    keyword_matches,
    match_fields,
)
from kaabil.integrations.openrouter import OpenRouterError
from kaabil.integrations.pdf_forms import PdfFormError, fill, filled_values, read_fields
from kaabil.integrations.storage import generate_key
from kaabil.main import create_app
from kaabil.models import FormDetails, Profile, StoredFile
from kaabil.repositories.mongo import connect, new_id, to_mongo
from kaabil.services.form_service import check_answer, pick_option
from kaabil.shared.domain import Fact
from tests.conftest import MONGO_URL
from tests.form_fakes import SCHOLARSHIP_FORM, flat_pdf, scholarship_form
from tests.test_chat_api import bearer, login

# ---------------------------------------------------------------- reading and filling


def test_reads_every_box_with_its_label_type_and_options() -> None:
    fields = {f.name: f for f in read_fields(scholarship_form())}
    assert set(fields) == {f.name for f in SCHOLARSHIP_FORM}
    assert fields["applicant_name"].label == "Name of the applicant (as on marksheet)"
    assert fields["applicant_name"].required
    assert fields["fatherName"].label == "father Name", "no tooltip: the name made readable"
    assert fields["gender"].type == "radio" and fields["gender"].options == ["Male", "Female", "Other"]
    assert fields["category"].type == "choice" and "OBC" in fields["category"].options
    assert fields["declaration"].type == "checkbox"
    assert fields["dob"].max_length == 10
    assert {f.page for f in fields.values()} == {1, 2}


def test_a_flat_or_broken_pdf_is_refused_with_a_clear_code() -> None:
    with pytest.raises(PdfFormError) as flat:
        read_fields(flat_pdf())
    assert flat.value.code == "form_not_fillable"
    with pytest.raises(PdfFormError) as junk:
        read_fields(b"%PDF-1.7 not really")
    assert junk.value.code == "pdf_unreadable"


def test_fill_writes_text_ticks_and_options_and_strips_scripts() -> None:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(scholarship_form())))
    writer._root_object[NameObject("/OpenAction")] = DictionaryObject(
        {NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("app.alert(1)")}
    )
    out = io.BytesIO()
    writer.write(out)
    blank = out.getvalue()
    fields = read_fields(blank)
    filled = fill(
        blank,
        {"applicant_name": "Priya Patil", "dob": "01/02/2005-extra", "gender": "Female", "declaration": True},
        fields,
    )
    values = filled_values(filled)
    assert values["applicant_name"] == "Priya Patil"
    assert values["dob"] == "01/02/2005", "cut to the box's length"
    assert values["gender"] == "/Female"
    assert values["declaration"] == "/Yes"
    assert "/OpenAction" not in PdfReader(io.BytesIO(filled)).root_object


# ---------------------------------------------------------------- matching


def test_keywords_match_the_usual_boxes_and_skip_office_use() -> None:
    fields = read_fields(scholarship_form())
    found = {m.field: m.key for m in keyword_matches(fields)}
    assert found["applicant_name"] == "full_name"
    assert found["fatherName"] == "father_name"
    assert found["dob"] == "date_of_birth"
    assert found["gender"] == "gender"
    assert found["category"] == "social_category"
    assert found["mobile"] == "phone"
    assert found["aadhaar"] == "aadhaar_number"
    assert found["college"] == "college_name"
    assert found["income"] == "family_income_inr_year"
    assert found["date"] == "today"
    assert "office_use" not in found and "declaration" not in found


def test_model_answers_are_checked_by_code() -> None:
    fields = read_fields(scholarship_form())
    index = {f.name: i for i, f in enumerate(fields)}
    items = [
        MatchItem(field=index["applicant_name"], key="full_name"),
        MatchItem(field=index["applicant_name"], key="father_name"),  # same box twice
        MatchItem(field=999, key="phone"),  # no such box
        MatchItem(field=index["declaration"], key="gender"),  # a tick box without `when`
        MatchItem(field=index["gender"], key="gender", when="female"),  # `when` only on tick boxes
        MatchItem(field=index["office_use"], key=None),
    ]
    matches = {m.field: m for m in check_matches(fields, items)}
    assert set(matches) == {"applicant_name", "gender"}
    assert matches["applicant_name"].key == "full_name"
    assert matches["gender"].when is None


class FakeFormApi:
    """Records what the model is shown; answers with fixed matches or fails."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.contexts: list[str] = []

    async def structured(self, system: str, context: str, schema: type[Any], **_: Any) -> Any:
        self.contexts.append(context)
        if self.fail:
            raise OpenRouterError("down", retryable=True)
        import json

        rows = json.loads(context)
        words = {"Name of the applicant (as on marksheet)": "full_name", "father Name": "father_name"}
        return FormMatchOut(
            matches=[MatchItem(field=r["field"], key=words.get(r["label"])) for r in rows]  # type: ignore[arg-type]
        )

    async def decide(self, state: str, questions: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("not used")

    async def aclose(self) -> None:
        return None


def test_the_model_is_used_first_and_keywords_when_it_fails() -> None:
    fields = read_fields(scholarship_form())
    ai = FakeFormApi()
    matches, by = asyncio.run(match_fields(ai, fields))
    assert by == "ai" and {m.key for m in matches} == {"full_name", "father_name"}
    down = FakeFormApi(fail=True)
    matches, by = asyncio.run(match_fields(down, fields))
    assert by == "keywords" and len(matches) > 5


# ---------------------------------------------------------------- answers


@pytest.mark.parametrize(
    ("key", "said", "kept"),
    [
        ("date_of_birth", "1-2-2005", "01/02/2005"),
        ("phone", "+91 98765 43210", "9876543210"),
        ("pin_code", "415 001", "415001"),
        ("aadhaar_number", "1234 5678 9012", "123456789012"),
        ("gender", "Girl", "female"),
        ("social_category", "Scheduled Caste", "sc"),
        ("bank_ifsc", "sbin 0001234", "SBIN0001234"),
        ("family_income_inr_year", "3,00,000", "300000"),
    ],
)
def test_answers_are_kept_in_a_standard_form(key: Any, said: str, kept: str) -> None:
    assert check_answer(key, said) == kept


@pytest.mark.parametrize(
    ("key", "said"),
    [
        ("date_of_birth", "next year"),
        ("phone", "12345"),
        ("aadhaar_number", "1234"),
        ("email", "priya at mail"),
    ],
)
def test_wrong_answers_say_what_is_wrong(key: Any, said: str) -> None:
    with pytest.raises(ApiError) as bad:
        check_answer(key, said)
    assert bad.value.status == 422 and bad.value.code == "invalid_answer"


def test_options_are_picked_by_meaning() -> None:
    assert pick_option("female", ["M", "F", "T"]) == "F"
    assert pick_option("general", ["SC", "ST", "OBC", "Open"]) == "Open"
    assert pick_option("obc", ["Male", "Female"]) is None


# ---------------------------------------------------------------- the API


@pytest.fixture
def settings(mongo_db_name: str) -> Settings:
    return Settings(
        env="test", mongo_url=MONGO_URL, mongo_db=mongo_db_name, file_encryption_key=generate_key()
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _student(client: TestClient, phone: str = "+919800000001") -> tuple[dict[str, str], str]:
    body = login(client, phone)
    return bearer(body["access_token"]), body["user"]["id"]


def _profile_facts(settings: Settings, student_id: str) -> None:
    async def run() -> None:
        db_client = connect(settings.mongo_url)
        try:
            profile = Profile(
                id=new_id(),
                student_id=student_id,
                facts=[
                    Fact(key="district", value="Satara", confirmed=True),
                    Fact(key="gender", value="female", confirmed=True),
                    Fact(key="family_income_inr_year", value=300000, confirmed=True),
                ],
            )
            await db_client[settings.mongo_db][Profile.collection].insert_one(to_mongo(profile))
        finally:
            await db_client.close()

    asyncio.run(run())


def _count(settings: Settings, collection: str, query: dict[str, Any]) -> int:
    async def run() -> int:
        db_client = connect(settings.mongo_url)
        try:
            return await db_client[settings.mongo_db][collection].count_documents(query)
        finally:
            await db_client.close()

    return asyncio.run(run())


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (300, 200), "white").save(out, "PNG")
    return out.getvalue()


def _upload(client: TestClient, auth: dict[str, str], data: bytes | None = None) -> dict[str, Any]:
    response = client.post(
        "/forms",
        headers=auth,
        files={"file": ("PM_Scholarship_Form.pdf", data or scholarship_form(), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_fill_a_form_end_to_end(client: TestClient, settings: Settings) -> None:
    auth, student_id = _student(client)
    assert client.patch("/me", headers=auth, json={"name": "Priya Patil"}).status_code == 200
    _profile_facts(settings, student_id)
    ai = FakeFormApi(fail=True)  # keywords match every usual box; the model is still asked first
    client.app.state.agent_api = ai  # type: ignore[attr-defined]

    form = _upload(client, auth)
    assert form["title"] == "PM Scholarship Form" and form["matched_by"] == "keywords"
    by_name = {f["name"]: f for f in form["fields"]}
    assert (
        by_name["applicant_name"]["value"] == "Priya Patil"
        and by_name["applicant_name"]["source"] == "profile"
    )
    assert by_name["district"]["value"] == "Satara"
    assert by_name["gender"]["value"] == "Female", "the profile's 'female' picks the form's own option"
    assert by_name["income"]["value"] == "300000"
    assert by_name["date"]["source"] == "worked_out"
    assert by_name["office_use"]["key"] is None and by_name["office_use"]["value"] is None
    missing = [q["key"] for q in form["missing"]]
    assert missing == [  # page 1 first, then page 2
        "date_of_birth",
        "social_category",
        "aadhaar_number",
        "father_name",
        "phone",
        "college_name",
    ]
    assert form["status"] == "needs_answers" and not form["has_pdf"]

    bad = client.patch(f"/forms/{form['id']}", headers=auth, json={"answers": {"phone": "12345"}})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_answer"

    answers = {
        "father_name": "Ramesh Patil",
        "date_of_birth": "1-2-2005",
        "social_category": "OBC",
        "phone": "9876543210",
        "aadhaar_number": "1234 5678 9012",
        "college_name": "Government Polytechnic, Satara",
    }
    form = client.patch(f"/forms/{form['id']}", headers=auth, json={"answers": answers}).json()
    assert form["missing"] == [] and form["status"] == "ready"
    by_name = {f["name"]: f for f in form["fields"]}
    assert by_name["category"]["value"] == "OBC" and by_name["dob"]["value"] == "01/02/2005"

    # The preview: the student ticks the declaration and changes one box.
    form = client.patch(
        f"/forms/{form['id']}",
        headers=auth,
        json={"fields": {"declaration": True, "district": "Satara (Maharashtra)"}},
    ).json()
    by_name = {f["name"]: f for f in form["fields"]}
    assert by_name["declaration"]["value"] is True and by_name["district"]["source"] == "you"
    assert (
        client.patch(f"/forms/{form['id']}", headers=auth, json={"fields": {"nope": "x"}}).status_code == 422
    )

    doc = client.post(
        "/documents",
        headers=auth,
        data={"type": "marksheet", "title": "Class 12 marksheet"},
        files={"file": ("marks.png", _png(), "image/png")},
    )
    assert doc.status_code == 201, doc.text
    assert client.get(f"/forms/{form['id']}/pdf", headers=auth).status_code == 409
    form = client.patch(
        f"/forms/{form['id']}", headers=auth, json={"document_ids": [doc.json()["id"]]}
    ).json()
    form = client.post(f"/forms/{form['id']}/fill", headers=auth).json()
    assert form["status"] == "filled" and form["has_pdf"]

    pdf = client.get(f"/forms/{form['id']}/pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert "attachment" in pdf.headers["content-disposition"]
    reader = PdfReader(io.BytesIO(pdf.content))
    assert len(reader.pages) == 2 + 1 + 1, "the form's 2 pages, the marksheet, the checklist"
    values = filled_values(pdf.content)
    assert values["applicant_name"] == "Priya Patil" and values["fatherName"] == "Ramesh Patil"
    assert values["district"] == "Satara (Maharashtra)" and values["declaration"] == "/Yes"
    assert "office_use" not in values

    # The next form reuses the answers.
    again = _upload(client, auth)
    assert again["missing"] == []
    listed = {f["id"]: f["status"] for f in client.get("/forms", headers=auth).json()}
    assert listed == {form["id"]: "filled", again["id"]: "ready"}

    # The model was shown the box labels only, never the student's data.
    seen = "".join(ai.contexts)
    assert len(ai.contexts) == 2 and "Name of the applicant" in seen
    for private in ("Priya", "Patil", "Satara", "300000", "9876543210", "123456789012", "Polytechnic"):
        assert private not in seen

    # Nobody else sees any of it.
    other, _ = _student(client, "+919800000002")
    assert client.get(f"/forms/{form['id']}", headers=other).status_code == 404
    assert client.get(f"/forms/{form['id']}/pdf", headers=other).status_code == 404
    assert client.get(f"/documents/{doc.json()['id']}/file", headers=other).status_code == 404
    assert client.get("/me/form-details", headers=other).json()["values"] == {}

    # Deleting the document takes it off the form.
    assert client.delete(f"/documents/{doc.json()['id']}", headers=auth).status_code == 204
    assert client.get(f"/forms/{form['id']}", headers=auth).json()["document_ids"] == []

    # Deleting the profile deletes every form, detail, document and file.
    assert _count(settings, StoredFile.collection, {"owner_id": student_id}) > 0
    assert client.delete("/profile/me", headers=auth).status_code == 204
    assert _count(settings, StoredFile.collection, {"owner_id": student_id}) == 0
    assert _count(settings, FormDetails.collection, {"student_id": student_id}) == 0
    assert client.get("/forms", headers=auth).json() == []


def test_a_scan_is_refused_and_details_can_be_edited(client: TestClient) -> None:
    auth, _ = _student(client)
    flat = client.post("/forms", headers=auth, files={"file": ("scan.pdf", flat_pdf(), "application/pdf")})
    assert flat.status_code == 422 and flat.json()["error"]["code"] == "form_not_fillable"
    photo = client.post("/forms", headers=auth, files={"file": ("form.png", _png(), "image/png")})
    assert photo.status_code == 415
    saved = client.patch("/me/form-details", headers=auth, json={"values": {"pin_code": "415 001"}})
    assert saved.json()["values"] == {"pin_code": "415001"}
    removed = client.patch("/me/form-details", headers=auth, json={"values": {"pin_code": ""}})
    assert removed.json()["values"] == {}


def test_only_students_use_forms(client: TestClient) -> None:
    assert client.get("/forms").status_code == 401


def test_box_names_with_dots_work_in_the_preview(client: TestClient) -> None:
    from tests.form_fakes import FakeField, make_form

    auth, _ = _student(client)
    name = "form1[0].page1[0].Remarks[0]"
    form = _upload(client, auth, make_form([FakeField(name, tooltip="Remarks")]))
    form = client.patch(
        f"/forms/{form['id']}", headers=auth, json={"fields": {name: "First in family"}}
    ).json()
    assert form["fields"][0]["value"] == "First in family"
    form = client.post(f"/forms/{form['id']}/fill", headers=auth).json()
    pdf = client.get(f"/forms/{form['id']}/pdf", headers=auth).content
    assert filled_values(pdf)[name] == "First in family"


def test_a_download_link_works_for_that_file_only(client: TestClient) -> None:
    auth, _ = _student(client)
    form = _upload(client, auth)
    assert client.post(f"/forms/{form['id']}/link", headers=auth).status_code == 409
    client.post(f"/forms/{form['id']}/fill", headers=auth)
    link = client.post(f"/forms/{form['id']}/link", headers=auth).json()
    assert link["expires_in"] == 300
    pdf = client.get(link["url"])  # no login token
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(link["url"][:-3] + "abc").status_code == 404
    client.post(f"/forms/{form['id']}/fill", headers=auth)  # a new filled file
    assert client.get(link["url"]).json()["error"]["code"] == "link_expired"


def test_a_generic_upload_type_is_read_from_the_file(client: TestClient) -> None:
    auth, _ = _student(client)
    sent = ("form.pdf", scholarship_form(), "application/octet-stream")
    assert client.post("/forms", headers=auth, files={"file": sent}).status_code == 201
    fake = ("form.pdf", _png(), "application/octet-stream")
    assert client.post("/forms", headers=auth, files={"file": fake}).status_code == 415
