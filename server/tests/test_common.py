from datetime import date

import pytest
from pydantic import ValidationError

from kaabil.schemas.common import Clause, RupeeRange, Source
from tests.examples import CHECKED, NOTICE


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


def test_ranges_are_ordered_and_sourced() -> None:
    RupeeRange(min=12000, max=18000, period="month", source=CHECKED)
    with pytest.raises(ValidationError):
        RupeeRange(min=18000, max=12000, period="month", source=CHECKED)
    with pytest.raises(ValidationError):
        RupeeRange.model_validate({"min": 1, "max": 2, "period": "month"})


def test_source_needs_a_date() -> None:
    assert Source(name="PLFS", checked_on=date(2026, 1, 1)).url is None
