"""Block customer PII before facts enter Chroma."""

from __future__ import annotations

import re

EMAIL = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")

# Names from inventory.db customers table — do not store in long-term memory.
CUSTOMER_NAMES = (
    "Harbor Machine Co",
    "Redwood Fabrication",
    "Lakeside HVAC",
    "Mesa Mining Supply",
)


def contains_pii(text: str) -> str | None:
    """Return a short reason if text must not be stored."""
    if EMAIL.search(text):
        return "email"
    if PHONE.search(text):
        return "phone"
    lowered = text.lower()
    for name in CUSTOMER_NAMES:
        if name.lower() in lowered:
            return "customer_name"
    if re.search(r"\b(customer|client)\s+(name|email|phone)\b", lowered):
        return "customer_field"
    if re.search(r"\b(sk-|api[_-]?key)\b", lowered):
        return "secret"
    return None