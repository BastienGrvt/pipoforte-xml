"""Which scores of the bank may be published (composers.txt says why the licence field is not enough)."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path


def plain(text: str | None) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _rules() -> tuple[re.Pattern, re.Pattern]:
    lines = [line.strip() for line in (Path(__file__).parent / "composers.txt").read_text().splitlines()]
    lines = [line for line in lines if line and not line.startswith("#")]
    anywhere = "|".join(line for line in lines if not line.startswith("="))
    return re.compile(anywhere), re.compile("|".join(line.removeprefix("=") for line in lines))


ANYWHERE, COMPOSER = _rules()


def allowed(entry: dict) -> bool:
    return bool(COMPOSER.search(plain(entry["composer"])) or ANYWHERE.search(plain(entry["title"])))
