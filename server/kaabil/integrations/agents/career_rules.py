"""Hard limits for career routes ("AI decides, rules guard"). No LLM here.

situation(studies, facts)  the student's situation from confirmed facts (Know me's studies, and what
                           Plan my path asked: stream, age, how far they can go)
check(route, situation)    status + plain-English reasons:
    now            the student already meets the entry requirement
    after_current  met once the current class or course is finished
    with_step      reachable, but needs a choice first (e.g. take Science in Class 11)
    blocked        cannot be met (stream already chosen, age limit passed) -> never shown
  plus watch-outs (city route vs how far they can go, cost vs income, marks below the minimum).
evaluate(career, situation) the best route for this student, or why every route is blocked.
reachable_levels(situation) the entry levels not closed to this student (vector search filter).

Ported from the prototype (voice_models&profiler_agent/career/rules.py); there the class and stream
were parsed from free text, here they come from structured, confirmed facts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, get_args

from kaabil.shared.careers import CareerEntry, CareerRoute, EntryLevel
from kaabil.shared.domain import FactValue, Studies

Status = Literal["now", "after_current", "with_step", "blocked"]
Stream = Literal["pcb", "pcm", "science", "commerce", "arts", "vocational"]

LEVELS = {"any": 0, "class_8": 8, "class_10": 10, "class_12": 12, "graduate": 15}
STREAM_REQ: dict[str, set[str]] = {
    "class_12_science": {"pcb", "pcm", "science"},
    "class_12_pcb": {"pcb"},
    "class_12_pcm_or_pcb": {"pcb", "pcm", "science"},
    "class_12_commerce": {"commerce"},
}
CHOOSE_IN_11 = {
    "class_12_pcb": "Science with Biology",
    "class_12_science": "Science",
    "class_12_pcm_or_pcb": "Science (Biology or Maths)",
    "class_12_commerce": "Commerce",
}
SCHOOL_STREAM: dict[str, Stream] = {
    "science_pcb": "pcb",
    "science_pcm": "pcm",
    "science": "science",
    "commerce": "commerce",
    "arts": "arts",
    "vocational": "vocational",
}
LOW_INCOME = 250_000
"""Rupees a year. Only used when the student confirmed their family income (Find money); never asked here."""
COSTLY = 150_000


@dataclass(frozen=True)
class Situation:
    completed: int = 0
    """Highest level finished: 8, 10, 12, 15 (a degree)."""
    current: str | None = None
    """class_9 .. class_12, iti, diploma, graduate, pg, or None when unknown."""
    years_to_next: int = 0
    stream: Stream | None = None
    age: float | None = None
    marks: float | None = None
    local_only: bool = False
    reach: str | None = None
    income: int | None = None
    district: str | None = None
    state: str | None = None
    known_studies: bool = False

    @property
    def low_income(self) -> bool:
        return self.income is not None and self.income <= LOW_INCOME

    def describe(self) -> str:
        """One plain line for the LLM and for teachers."""
        parts = [f"now in {self.current or 'unknown class or course'}"]
        if self.stream:
            parts.append(f"stream {self.stream}")
        if self.age is not None:
            parts.append(f"age {self.age:g}")
        if self.reach:
            parts.append(f"can go to study: {self.reach}")
        if self.district or self.state:
            parts.append("lives in " + ", ".join(p for p in (self.district, self.state) if p))
        if self.low_income:
            parts.append("money is tight")
        return "; ".join(parts)


@dataclass(frozen=True)
class Check:
    status: Status
    reasons: list[str] = field(default_factory=list)
    watch: list[str] = field(default_factory=list)
    years_wait: int | None = 0


@dataclass(frozen=True)
class Evaluation:
    eligible: bool
    route: CareerRoute | None = None
    check: Check | None = None
    options: list[str] = field(default_factory=list)
    why_not: str = ""


def _number(value: FactValue | None) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    m = re.search(r"\d+(?:\.\d+)?", value.replace(",", ""))
    return float(m.group()) if m else None


def _course_stream(name: str) -> Stream | None:
    n = name.lower()
    if re.search(r"\bbio|nursing|pharm|b\.?\s?sc.*(bio|zoo|bot)", n):
        return "pcb"
    if re.search(r"b\.?\s?tech|\bb\.?\s?e\b|\bbca\b|math|computer|engineer", n):
        return "pcm"
    if re.search(r"science|b\.?\s?sc", n):
        return "science"
    if re.search(r"commerce|b\.?\s?com|\bbba\b|account", n):
        return "commerce"
    if re.search(r"\bb\.?\s?a\b|arts|humanities", n):
        return "arts"
    return None


def situation(studies: Studies, facts: dict[str, FactValue]) -> Situation:
    """`facts` holds only confirmed facts, by key."""
    completed, current, years = 0, None, 0
    year = studies.year_of_study or 1
    if studies.class_level is not None:
        n = studies.class_level
        if n <= 10:
            completed, current, years = n - 1, f"class_{n}", 10 - n + 1
        else:
            completed, current, years = 10, f"class_{n}", 12 - n + 1
    elif studies.course_level == "iti":
        completed, current, years = 10, "iti", max(0, 2 - year)
    elif studies.course_level == "diploma":
        completed, current, years = 10, "diploma", max(1, 3 - year + 1)
    elif studies.course_level == "ug":
        completed, current, years = 12, "graduate", max(0, 3 - year + 1)
    elif studies.course_level == "pg":
        completed, current, years = 15, "pg", 0
    stream: Stream | None = None
    if current in ("class_11", "class_12") and isinstance(facts.get("school_stream"), str):
        stream = SCHOOL_STREAM.get(str(facts["school_stream"]))
    elif studies.course_name:
        stream = _course_stream(studies.course_name)
    reach = facts.get("can_relocate")
    reach_s = str(reach) if isinstance(reach, str) else None
    income = _number(facts.get("family_income_inr_year"))
    return Situation(
        completed=completed,
        current=current,
        years_to_next=years,
        stream=stream,
        age=_number(facts.get("age")),
        marks=_number(facts.get("last_exam_percent")),
        local_only=reach_s in ("home", "district"),
        reach=reach_s,
        income=int(income) if income is not None else None,
        district=studies.district,
        state=studies.state,
        known_studies=not studies.is_empty(),
    )


def check(route: CareerRoute, sit: Situation) -> Check:
    need = route.from_
    base = "class_12" if need.startswith("class_12") else need
    level = LEVELS[base]
    reasons: list[str] = []
    watch: list[str] = []
    status: Status = "now"
    years_wait = 0
    if level > sit.completed:
        cur = sit.current or ""
        reach = {"class_10": 10, "class_12": 12, "graduate": 15}.get(base, level)
        finish_gives = (
            10
            if cur in {f"class_{n}" for n in range(6, 11)}
            else 12
            if cur in ("class_11", "class_12")
            else 15
            if cur == "graduate"
            else 10
        )
        if sit.current is not None and reach <= finish_gives:
            status, years_wait = "after_current", sit.years_to_next
            target = {10: "Class 10", 12: "Class 12", 15: "your degree"}[finish_gives]
            if cur == "iti":
                target = "your ITI"
            elif cur == "diploma":
                target = "your diploma"
            reasons.append(f"after you finish {target}")
        else:
            status = "with_step"
            years_wait = sit.years_to_next + (
                2 if base == "class_12" else 3 if sit.current in ("class_11", "class_12", "iti") else 5
            )
            reasons.append(
                {
                    "class_12": "after Class 12",
                    "graduate": "after a degree (3 years after Class 12)",
                    "class_10": "after Class 10",
                }.get(base, "after more study")
            )
    if need in STREAM_REQ:
        ok = STREAM_REQ[need]
        if sit.completed >= 12 or sit.current in ("class_11", "class_12"):
            if sit.stream and sit.stream not in ok and not (sit.stream == "science" and ok & {"pcb", "pcm"}):
                wanted = need.replace("class_12_", "").replace("_", " ").upper()
                return Check(
                    "blocked", [f"needs {wanted} in Class 12; your stream is {sit.stream}"], [], None
                )
            if not sit.stream:
                watch.append(
                    "check your Class 11-12 subjects: this route needs "
                    + need.replace("class_12_", "").replace("_", " ").upper()
                )
        else:
            if status == "now":
                status = "with_step"
            reasons.append(f"choose {CHOOSE_IN_11[need]} in Class 11")
    if route.needs_maths and sit.stream in ("pcb", "commerce", "arts") and sit.completed >= 12:
        watch.append("this route expects Maths in Class 12")
    if sit.age is not None:
        at = sit.age + (years_wait or 0)
        if route.max_age is not None and at > route.max_age:
            return Check(
                "blocked", [f"age limit is {route.max_age:g}; you would be about {int(at)}"], [], None
            )
        if route.min_age is not None and at < route.min_age:
            reasons.append(f"minimum age {route.min_age:g}; you can start at {route.min_age:g}")
        if route.max_age is not None:
            watch.append(f"age limit {route.min_age or 0:g}-{route.max_age:g} at the time of applying")
    elif route.max_age is not None:
        watch.append(f"age limit {route.min_age or 0:g}-{route.max_age:g}: check yours before applying")
    if route.min_marks is not None and sit.marks is not None and sit.marks < route.min_marks:
        watch.append(f"needs {route.min_marks:g}% in Class 12; your last result was {sit.marks:g}%")
    if route.where == "city" and sit.local_only:
        watch.append("this route usually means moving to a city, which clashes with how far you can go")
    if sit.low_income and route.cost.max >= COSTLY:
        watch.append("can be costly: pick a government college and check scholarships")
    return Check(status, reasons, watch, years_wait)


def reachable_levels(sit: Situation) -> list[EntryLevel]:
    """Entry levels a route may have and still be open to this student, judged by `check` itself on a
    plain route at each level: only a stream already chosen closes a level (a Commerce graduate cannot
    take a Class 12 Biology route). Plan my path's vector search uses this as a hard filter; `check`
    and `evaluate` still run on every path it finds (age limits and the rest)."""
    open_levels: list[EntryLevel] = []
    for level in get_args(EntryLevel):
        probe = CareerRoute.model_validate(
            {
                "id": "probe",
                "from": level,
                "label": "probe",
                "where": "local",
                "duration": "-",
                "cost": {"min": 0, "max": 0},
                "steps": ["probe"],
            }
        )
        if check(probe, sit).status != "blocked":
            open_levels.append(level)
    return open_levels


def evaluate(career: CareerEntry, sit: Situation) -> Evaluation:
    """Best route for this student (now > after_current > with_step), or why none is open."""
    order = {"now": 0, "after_current": 1, "with_step": 2}
    best: tuple[tuple[int, int, int], CareerRoute, Check] | None = None
    options: list[str] = []
    first_block = ""
    for route in career.routes:
        c = check(route, sit)
        if c.status == "blocked":
            first_block = first_block or (c.reasons[0] if c.reasons else "")
            continue
        options.append(route.id)
        penalty = 1 if sit.local_only and route.where == "city" else 0
        key = (order[c.status] + penalty, c.years_wait or 0, route.cost.max)
        if best is None or key < best[0]:
            best = (key, route, c)
    if best is None:
        return Evaluation(eligible=False, why_not=first_block)
    return Evaluation(eligible=True, route=best[1], check=best[2], options=options)
