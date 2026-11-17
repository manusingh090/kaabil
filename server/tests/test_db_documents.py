from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from kaabil.schemas.db import ALL_DOCUMENTS, EMBEDDING_DIM, Document, Profile, SchemeRules, User
from kaabil.schemas.domain import PaySplit

OID = "665f1c2ab3e4d5f6a7b8c9d0"


def test_collection_names_are_unique() -> None:
    names = [doc.collection for doc in ALL_DOCUMENTS]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("doc", ALL_DOCUMENTS, ids=lambda d: d.collection)
def test_indexes_point_at_real_fields(doc: type[Document]) -> None:
    fields = {f.alias or name for name, f in doc.model_fields.items()}
    for index in doc.indexes:
        for path, _ in index.keys:
            assert path.split(".")[0] in fields, f"{doc.collection}.{index.name} uses unknown field {path}"


@pytest.mark.parametrize("doc", ALL_DOCUMENTS, ids=lambda d: d.collection)
def test_index_names_unique_per_collection(doc: type[Document]) -> None:
    names = [i.name for i in doc.indexes]
    assert len(names) == len(set(names))


def test_user_reads_mongo_id_and_rejects_unknown_fields() -> None:
    raw = {"_id": OID, "role": "student", "phone_hash": "h" * 64, "phone_enc": "enc"}
    user = User.model_validate(raw)
    assert user.id == OID
    assert user.model_dump(by_alias=True)["_id"] == OID
    with pytest.raises(ValidationError):
        User.model_validate({**raw, "phone": "+919800000001"})


def test_profile_embedding_must_be_bge_m3_size() -> None:
    Profile.model_validate({"_id": OID, "student_id": OID, "embedding": [0.0] * EMBEDDING_DIM})
    with pytest.raises(ValidationError):
        Profile.model_validate({"_id": OID, "student_id": OID, "embedding": [0.0] * 768})


def test_profile_holds_one_fact_per_key() -> None:
    fact = {"key": "family_income_inr_year", "value": 300000, "said_as": "teen lakh", "confirmed": True}
    Profile.model_validate({"_id": OID, "student_id": OID, "facts": [fact]})
    with pytest.raises(ValidationError):
        Profile.model_validate({"_id": OID, "student_id": OID, "facts": [fact, {**fact, "value": 400000}]})


def test_rules_need_a_known_fact() -> None:
    rule = {
        "criterion_id": "regular_course",
        "fact": "study_mode",
        "op": "==",
        "value": "regular",
        "clause_id": "3.1",
        "message": "Regular courses only",
    }
    base = {
        "_id": OID,
        "scheme_id": "central_sector_scholarship",
        "version": 1,
        "status": "live",
        "proposed_by": "person",
        "approved_by": OID,
        "approved_at": datetime.now(UTC),
    }
    SchemeRules.model_validate({**base, "rules": [rule]})
    with pytest.raises(ValidationError):
        SchemeRules.model_validate({**base, "rules": [{**rule, "fact": "caste"}]})


def test_pay_split_must_add_up() -> None:
    assert PaySplit().total == 100
    with pytest.raises(ValidationError):
        PaySplit(student=80)
