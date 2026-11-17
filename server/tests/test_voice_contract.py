import pytest
from pydantic import ValidationError

from kaabil.integrations.voice import TranslateIn


def test_scheme_names_travel_as_locked_placeholders() -> None:
    body = TranslateIn.model_validate(
        {
            "text": "You may qualify for __T1__.",
            "source": "en",
            "target": "hi",
            "locked_terms": [
                {
                    "placeholder": "__T1__",
                    "source": "Central Sector Scholarship",
                    "target": "Central Sector Scholarship",
                }
            ],
        }
    )
    assert body.locked_terms[0].placeholder == "__T1__"
    with pytest.raises(ValidationError):
        TranslateIn.model_validate(
            {**body.model_dump(), "locked_terms": [{"placeholder": "T1", "source": "a", "target": "b"}]}
        )
