"""Small deterministic redactions for the profile prototype.

These cover phone/email/Aadhaar-like numbers and the known account name. They are not a substitute
for the planned Presidio integration; profile prompts never request additional personal details.
"""

import re

PATTERNS = (
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\w)(?:\+91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\w)"),
    re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"),
)


def redact(text: str, name: str = "") -> str:
    for pattern in PATTERNS:
        text = pattern.sub("[personal detail removed]", text)
    if name.strip():
        text = re.sub(r"(?<!\w)" + re.escape(name.strip()) + r"(?!\w)", "[name removed]", text, flags=re.I)
    return text
