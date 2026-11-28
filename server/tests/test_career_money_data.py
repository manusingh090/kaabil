"""The cost data file: valid, sourced, and every id is a real career and route."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.seed_career_money import DEFAULT, read_money
from scripts.seed_careers import read_catalogue


def test_the_data_file_loads_and_matches_the_career_catalogue() -> None:
    money = read_money()
    assert money.careers, "at least one path"
    assert money.unknown_ids(read_catalogue()) == []
    for career in money.careers:
        for route in career.routes:
            for figure in (route.fees, route.exams, route.materials):
                assert figure is None or figure.source.url.scheme == "https"
        if career.salary:
            assert career.salary.start.sources


def test_an_unknown_career_or_route_id_fails(tmp_path: Path) -> None:
    raw = json.loads(DEFAULT.read_text(encoding="utf-8"))
    raw["careers"][0]["routes"][0]["route_id"] = "no_such_route"
    raw["careers"][1]["career_id"] = "no_such_career"
    bad = tmp_path / "money.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="no_such_career") as info:
        read_money(bad)
    assert "no_such_route" in str(info.value)
