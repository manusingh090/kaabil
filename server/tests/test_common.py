import pytest
from pydantic import ValidationError

from kaabil.shared.common import Clause
from tests.examples import NOTICE


def test_clause_links_must_be_official() -> None:
    good = {"scheme_id": "nmmss", "clause_id": "2", "text": "...", "source_url": NOTICE}
    Clause.model_validate(good)
    for bad in (
        "https://scholarship-help.com/apply",
        "http://scholarships.gov.in/x",
        "https://gov.in.example.com/x",
    ):
        with pytest.raises(ValidationError):
            Clause.model_validate({**good, "source_url": bad})
