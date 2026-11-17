import pytest

from kaabil.schemas.db import ALL_DOCUMENTS, EMBEDDING_DIM
from kaabil.vector import VectorField, VectorIndex, load_indexes

INDEXES = load_indexes()
BY_COLLECTION = {doc.collection: doc for doc in ALL_DOCUMENTS}


def test_names_are_unique() -> None:
    assert len({i.name for i in INDEXES}) == len(INDEXES)


@pytest.mark.parametrize("index", INDEXES, ids=lambda i: i.name)
def test_index_matches_the_document_model(index: VectorIndex) -> None:
    doc = BY_COLLECTION[index.collection]
    for field in index.definition.fields:
        assert field.path.split(".")[0] in doc.model_fields, f"{index.name}: unknown path {field.path}"
    vectors = [f for f in index.definition.fields if isinstance(f, VectorField)]
    assert len(vectors) == 1
    assert vectors[0].num_dimensions == EMBEDDING_DIM
