"""Notifications and background jobs: the small types every layer shares."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

Channel = Literal["in_app", "whatsapp"]
"""in_app is stored only and shown when the person uses the app (no push); whatsapp goes through the
WhatsApp integration (until a sender is plugged in, such a notification waits as queued)."""

NotificationStatus = Literal["queued", "sent", "read", "failed"]

JobStatus = Literal["pending", "done", "failed"]
"""pending: waits for its run time (or runs now); done: finished once; failed: gave up after max attempts.
A recurring job never ends: after each run, or after its last failed attempt, it waits for its next turn."""

NotificationKey = Annotated[
    str,
    Field(
        pattern=r"^[A-Za-z0-9:_.-]{1,200}$",
        examples=["deadline:central_sector_scholarship:665f1c2ab3e4d5f6a7b8c9d0:7d"],
        description="Unique per notification, so the same one is never made or sent twice",
    ),
]
TextKey = Annotated[
    str,
    Field(
        pattern=r"^[a-z0-9_]+(\.[a-z0-9_]+)*$",
        max_length=100,
        examples=["deadline.days_left"],
        description="Which text to show; the words are written per language from this key and `values`",
    ),
]
NotificationValues = dict[str, str | int]
"""Values for the text (a scheme name, days left...). Never private answers such as income or caste."""

JobKind = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64, examples=["heartbeat"])]
