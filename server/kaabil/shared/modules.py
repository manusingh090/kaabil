"""Mentor modules: short courses a mentor writes and sells to students.

A module is a few lessons (text, with an optional link to a video or a page). The mentor sets the price in
rupees (0 for free). Payment is simulated in the prototype: a purchase records the split, nothing is charged.
Kaabil keeps `KAABIL_SHARE_PERCENT` of each sale for servers, support and audits; the mentor gets the rest.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, HttpUrl

from kaabil.shared.common import Model

MAX_MODULE_PRICE = 5000
"""Rupees. A cap so a slip of the finger never asks a village student for a big amount."""

KAABIL_SHARE_PERCENT = 20
"""Of every module sale (the mentor gets 80%). The team can change it; amounts are worked out in code."""

PurchaseStatus = Literal["simulated"]
"""Prototype: no money moves. Real payments (UPI through a payment gateway) come later."""


class Lesson(Model):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=4000, description="What the student reads")
    link: HttpUrl | None = Field(None, description="A video or page to go with the lesson")


def split(price: int) -> tuple[int, int]:
    """(mentor, kaabil) rupees of a sale at `price`. Kaabil's share is rounded down."""
    kaabil = price * KAABIL_SHARE_PERCENT // 100
    return price - kaabil, kaabil
