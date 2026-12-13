"""Rupee amounts in words, for bills.

Both languages group digits the South Asian way — hundred, thousand, lakh,
crore — as a Nepali reader expects:

    123456.50 → "Rupees One Lakh Twenty-Three Thousand Four Hundred Fifty-Six
                 and Fifty Paisa Only"
              → "रुपैयाँ एक लाख तेइस हजार चार सय छपन्न र पचास पैसा मात्र"

Exact: works on Decimal, never float. Amounts are rounded to the paisa
(half-up) first, matching how the database rounds.

The Nepali number words (1–99 are irregular) should be checked by a native
reader before bills go to customers — see docs/05-open-questions.md D21.
"""

from decimal import ROUND_HALF_UP, Decimal

_EN_ONES = (
    "Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen "
    "Sixteen Seventeen Eighteen Nineteen"
).split()
_EN_TENS = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()

# 0–99. Nepali has a separate word for every number below a hundred.
_NE = (
    "शून्य एक दुई तीन चार पाँच छ सात आठ नौ "
    "दश एघार बाह्र तेह्र चौध पन्ध्र सोह्र सत्र अठार उन्नाइस "
    "बीस एक्काइस बाइस तेइस चौबीस पच्चीस छब्बीस सत्ताइस अट्ठाइस उनन्तीस "
    "तीस एकतीस बत्तीस तेत्तीस चौँतीस पैँतीस छत्तीस सैँतीस अठतीस उनन्चालीस "
    "चालीस एकचालीस बयालीस त्रिचालीस चवालीस पैँतालीस छयालीस सतचालीस अठचालीस उनन्चास "
    "पचास एकाउन्न बाउन्न त्रिपन्न चवन्न पचपन्न छपन्न सन्ताउन्न अन्ठाउन्न उनन्साठी "
    "साठी एकसट्ठी बयसट्ठी त्रिसट्ठी चौसट्ठी पैँसट्ठी छयसट्ठी सतसट्ठी अठसट्ठी उनन्सत्तरी "
    "सत्तरी एकहत्तर बहत्तर त्रिहत्तर चौहत्तर पचहत्तर छयहत्तर सतहत्तर अठहत्तर उनासी "
    "असी एकासी बयासी त्रियासी चौरासी पचासी छयासी सतासी अठासी उनान्नब्बे "
    "नब्बे एकान्नब्बे बयान्नब्बे त्रियान्नब्बे चौरान्नब्बे पन्चानब्बे छयान्नब्बे सन्तान्नब्बे अन्ठान्नब्बे उनान्सय"
).split()
assert len(_NE) == 100

# Largest unit first. Above a crore the count of crores is itself spelled out
# ("Ninety-Nine Thousand Crore"), so any amount the app stores (< 10^12) works.
_EN_UNITS = ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand"), (100, "Hundred"))
_NE_UNITS = ((10**7, "करोड"), (10**5, "लाख"), (1000, "हजार"), (100, "सय"))


def _en_below_100(n: int) -> str:
    if n < 20:
        return _EN_ONES[n]
    tens, ones = divmod(n, 10)
    return _EN_TENS[tens] + (f"-{_EN_ONES[ones]}" if ones else "")


def _spell(n: int, units: tuple[tuple[int, str], ...], below_100) -> str:  # type: ignore[no-untyped-def]
    parts: list[str] = []
    for size, name in units:
        if n >= size:
            count, n = divmod(n, size)
            parts.append(f"{_spell(count, units, below_100)} {name}")
    if n:
        parts.append(below_100(n))
    return " ".join(parts)


def _split(amount: Decimal) -> tuple[int, int]:
    if amount < 0:
        raise ValueError("amount must not be negative")
    paisa_total = int(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100)
    return divmod(paisa_total, 100)


def amount_in_words_en(amount: Decimal) -> str:
    rupees, paisa = _split(amount)
    words = f"Rupees {_spell(rupees, _EN_UNITS, _en_below_100) if rupees else 'Zero'}"
    if paisa:
        words += f" and {_en_below_100(paisa)} Paisa"
    return words + " Only"


def amount_in_words_ne(amount: Decimal) -> str:
    rupees, paisa = _split(amount)
    words = f"रुपैयाँ {_spell(rupees, _NE_UNITS, _NE.__getitem__) if rupees else _NE[0]}"
    if paisa:
        words += f" र {_NE[paisa]} पैसा"
    return words + " मात्र"


def amount_in_words(amount: Decimal, language: str) -> str:
    return amount_in_words_ne(amount) if language == "ne" else amount_in_words_en(amount)
