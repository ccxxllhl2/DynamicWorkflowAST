"""Description length checks for connector manuals."""

from __future__ import annotations

import re

WORD_LIMIT = 50
_TOKEN = re.compile(r"[A-Za-z0-9_]+|[\u3400-\u9fff]")


def count_words(text: str) -> int:
    return len(_TOKEN.findall(text or ""))


def require_description(text: str, label: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError(f"{label} description is required")
    words = count_words(cleaned)
    if words > WORD_LIMIT:
        raise ValueError(f"{label} description must be at most {WORD_LIMIT} words")
    return cleaned
