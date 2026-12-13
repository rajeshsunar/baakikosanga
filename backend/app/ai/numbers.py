"""Numbers in Nepali, Romanised Nepali and English — and the figure guard.

1. `parse_number` turns what a shopkeeper (or the model) writes into an exact
   Decimal: "५", "1,250", "पाँच", "साढे तीन" (3.5), "डेढ" (1.5), "२ दर्जन"
   (24), "dui saya" (200). Critical values therefore don't rest on the model
   alone (docs/03-ai-assistant.md §7).

2. `unsupported_figures` is the anti-hallucination guard (§5): every number
   in the assistant's reply must appear in what the tools returned this turn,
   in the user's own message, or in today's date. Anything else is a figure
   the model made up, and the reply is replaced.
"""

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.amount_words import _NE

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_WORDS: dict[str, Decimal] = {word: Decimal(n) for n, word in enumerate(_NE)}
_WORDS.update(
    {
        # Common alternative spellings.
        "दस": Decimal(10), "पांच": Decimal(5), "तिन": Decimal(3), "छः": Decimal(6), "बाह्": Decimal(12),
        # Romanised Nepali.
        "ek": Decimal(1), "euta": Decimal(1), "dui": Decimal(2), "duita": Decimal(2), "tin": Decimal(3),
        "teen": Decimal(3), "char": Decimal(4), "chaar": Decimal(4), "panch": Decimal(5), "paanch": Decimal(5),
        "chha": Decimal(6), "saat": Decimal(7), "sat": Decimal(7), "aath": Decimal(8),
        "nau": Decimal(9), "das": Decimal(10), "dash": Decimal(10), "bis": Decimal(20), "bees": Decimal(20),
        "pachis": Decimal(25), "tis": Decimal(30), "pachas": Decimal(50),
        # English.
        "one": Decimal(1), "two": Decimal(2), "three": Decimal(3), "four": Decimal(4), "five": Decimal(5),
        "six": Decimal(6), "seven": Decimal(7), "eight": Decimal(8), "nine": Decimal(9), "ten": Decimal(10),
        "eleven": Decimal(11), "twelve": Decimal(12), "fifteen": Decimal(15), "twenty": Decimal(20),
        "thirty": Decimal(30), "forty": Decimal(40), "fifty": Decimal(50), "hundred": Decimal(100),
        # Fractions said as one word.
        "डेढ": Decimal("1.5"), "dedh": Decimal("1.5"), "derh": Decimal("1.5"),
        "अढाई": Decimal("2.5"), "adhai": Decimal("2.5"), "aadhi": Decimal("0.5"), "आधा": Decimal("0.5"),
        "half": Decimal("0.5"),
    }
)
# Multipliers: "पाँच सय" = 500, "२ दर्जन" = 24.
_MULTIPLIERS: dict[str, Decimal] = {
    "सय": Decimal(100), "saya": Decimal(100), "sae": Decimal(100), "say": Decimal(100), "hundred": Decimal(100),
    "हजार": Decimal(1000), "hajar": Decimal(1000), "hazar": Decimal(1000), "thousand": Decimal(1000),
    "लाख": Decimal(100_000), "lakh": Decimal(100_000), "करोड": Decimal(10_000_000), "crore": Decimal(10_000_000),
    "दर्जन": Decimal(12), "darjan": Decimal(12), "dozen": Decimal(12),
}
_HALF_MORE = {"साढे", "साढ़े", "sadhe", "saadhe"}  # "साढे तीन" = 3.5

# Filler that may surround a number: currency marks, counters.
_FILLER = {"रु", "रु.", "rs", "rs.", "npr", "रुपैयाँ", "rupees", "rupaiya", "वटा", "ota", "wota", "ta", "ओटा", "cha"}

_NUMERIC = re.compile(r"^-?\d+(?:\.\d+)?$")


def _digits(text: str) -> str:
    return text.translate(_DEVANAGARI_DIGITS)


def parse_number(value: object) -> Decimal | None:
    """An exact Decimal for a number written in digits or words, else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))  # repr is the shortest exact round-trip text
    if isinstance(value, Decimal):
        return value
    if not isinstance(value, str):
        return None

    text = _digits(value).strip().lower().replace(",", "")
    text = re.sub(r"^(rs\.?|रु\.?|npr)\s*", "", text)
    if _NUMERIC.match(text):
        return Decimal(text)
    if text.startswith("-"):
        return None  # a minus sign with words after it — don't guess


    tokens = [t for t in re.split(r"[\s\-]+", text) if t and t not in _FILLER]
    if not tokens:
        return None
    total = Decimal(0)
    current: Decimal | None = None
    half_more = False
    for token in tokens:
        if token in _HALF_MORE:
            half_more = True
            continue
        if _NUMERIC.match(token):
            number: Decimal | None = Decimal(token)
        else:
            number = _WORDS.get(token)
        if number is not None:
            if current is not None and token not in _MULTIPLIERS:
                return None  # "पाँच छ" — two numbers side by side is ambiguous
            current = number + (Decimal("0.5") if half_more else 0)
            half_more = False
            continue
        multiplier = _MULTIPLIERS.get(token)
        if multiplier is None:
            return None  # an unknown word — not a number we can trust
        base = current if current is not None else Decimal(1)
        if multiplier >= 1000 and multiplier != 12:
            total += base * multiplier
            current = None
        else:
            current = base * multiplier
    if half_more:
        return None
    result = total + (current or 0)
    return result if (current is not None or total) else None


# ── the figure guard ─────────────────────────────────────────────────

# A number as it appears in prose: 1,250 · १२५० · 12.50 · 2083/84 (two numbers).
_IN_TEXT = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
# "1." / "2)" / "①" at the start of a line: list numbering, not a figure.
_LIST_MARKER = re.compile(r"^\s*\d{1,2}[.)]\s", re.MULTILINE)


def numbers_in_text(text: str) -> set[Decimal]:
    text = _LIST_MARKER.sub(" ", _digits(text))
    found: set[Decimal] = set()
    for match in _IN_TEXT.findall(text):
        cleaned = match.replace(",", "").rstrip(".")
        try:
            found.add(Decimal(cleaned).normalize())
        except InvalidOperation:
            continue
    return found


def numbers_in_data(data: Any) -> set[Decimal]:
    """Every number inside a tool result: numeric values, numbers inside
    strings (product names like "Coke 500ml", dates), and list lengths."""
    found: set[Decimal] = set()

    def walk(value: Any) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float, Decimal)):
            number = parse_number(value)
            if number is not None:
                found.add(number.normalize())
        elif isinstance(value, str):
            found.update(numbers_in_text(value))
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            found.add(Decimal(len(value)))
            for item in value:
                walk(item)

    walk(data)
    return found


def unsupported_figures(reply: str, sources: Iterable[Any]) -> set[Decimal]:
    """Numbers in `reply` that none of `sources` contains."""
    allowed: set[Decimal] = set()
    for source in sources:
        allowed |= numbers_in_text(source) if isinstance(source, str) else numbers_in_data(source)
    return {n for n in numbers_in_text(reply) if n not in allowed}
