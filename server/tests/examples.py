"""Real examples from docs/KAABIL.md, reused by the tests."""

from kaabil.schemas.common import Clause, Source

NOTICE = "https://scholarships.gov.in/public/schemeGuidelines/CSSS_Guidelines.pdf"
CSS = "central_sector_scholarship"
CHECKED = Source.model_validate({"name": "NSP scheme guidelines", "url": NOTICE, "checked_on": "2026-11-01"})


def clause(clause_id: str, text: str) -> Clause:
    return Clause.model_validate(
        {"scheme_id": CSS, "clause_id": clause_id, "text": text, "source_url": NOTICE}
    )
