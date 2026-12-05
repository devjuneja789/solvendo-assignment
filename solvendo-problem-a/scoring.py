"""Score candidate pairs using names and corroborating register fields."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache

from candidates import CandidateIndex, address_key, name_trigrams, reference_key
from records import WORD, normalize_name


ACCEPTANCE_SCORE = 98
MONTHS = {
    month: number
    for number, month in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1)
}


@lru_cache(maxsize=32768)
def incorporation_date(value):
    """Return the year and possible full dates, including ambiguous slash dates."""
    parts = WORD.findall(value.casefold())
    if len(parts) == 1 and re.fullmatch(r"[0-9]{4}", parts[0]):
        return int(parts[0]), frozenset()
    if len(parts) != 3:
        return None, frozenset()

    first, middle, last = parts
    if first.isascii() and first.isdecimal() and last.isascii() and last.isdecimal():
        if len(first) == 4 and middle.isascii() and middle.isdecimal():
            year = int(first)
            month_days = ((int(middle), int(last)),)
        elif len(last) == 4 and middle.isascii() and middle.isdecimal():
            year = int(last)
            month_days = ((int(middle), int(first)), (int(first), int(middle)))
        elif len(last) == 4 and middle[:3] in MONTHS:
            year = int(last)
            month_days = ((MONTHS[middle[:3]], int(first)),)
        else:
            return None, frozenset()
    else:
        return None, frozenset()

    dates = set()
    for month, day in month_days:
        try:
            dates.add(date(year, month, day))
        except ValueError:
            continue
    return (year, frozenset(dates)) if dates else (None, frozenset())


@dataclass(slots=True)
class Profile:
    name: str
    compact_name: str
    trigrams: set
    tokens: set
    country: str
    city: tuple
    address: str
    date: tuple
    reference: str

    @classmethod
    def from_row(cls, row):
        _, name = normalize_name(row["name"])
        name_parts = name.split()
        city = unicodedata.normalize("NFKD", row["city"].casefold())
        city_words = tuple(WORD.findall("".join(c for c in city if not unicodedata.combining(c))))
        city_words = () if city_words in (("na",), ("n", "a")) else city_words
        country = row["jurisdiction"].strip().upper()
        return cls(
            name, "".join(name_parts), name_trigrams(name), set(name_parts) - {"and"},
            country if len(country) == 2 and country.isalpha() else "",
            city_words, address_key(row["address_line"]),
            incorporation_date(row["incorporated"]), reference_key(row["registry_ref"]),
        )


def city_score(a, b):
    if not a or not b:
        return 0
    if a == b:
        return 6
    short, long = sorted((a, b), key=lambda city: len("".join(city)))
    short_name, long_name = "".join(short), "".join(long)
    if short_name == long_name or short_name == "".join(word[0] for word in long):
        return 4
    if len(short) == len(long) and all(len(x) >= 3 and y.startswith(x) for x, y in zip(short, long)):
        return 4
    return -7


def date_score(a, b):
    a_year, a_dates = a
    b_year, b_dates = b
    if a_year is None or b_year is None:
        return 0
    if a_year != b_year:
        return -27
    if not a_dates or not b_dates:
        return 9
    return -16 if a_dates.isdisjoint(b_dates) else 17


def name_score(a, b):
    if not a.name or not b.name:
        return 0
    if a.name == b.name:
        return 100
    if a.compact_name == b.compact_name:
        return 98

    trigram_count = len(a.trigrams) + len(b.trigrams)
    trigram_dice = 2 * len(a.trigrams & b.trigrams) / trigram_count if trigram_count else 0
    shared_tokens = len(a.tokens & b.tokens)
    token_count = len(a.tokens) + len(b.tokens)
    token_dice = 2 * shared_tokens / token_count if token_count else 0
    if trigram_dice < 0.50 and token_dice < 0.60:
        return 80 * max(trigram_dice, token_dice)

    similarity = SequenceMatcher(None, a.compact_name, b.compact_name, autojunk=False).ratio()
    # A token comparison also lets a reordered name retain strong evidence.
    return 100 * max(similarity, 0.98 * token_dice)


def pair_score(a, b):
    score = name_score(a, b)
    if a.country and b.country:
        score += 3 if a.country == b.country else -24
    score += city_score(a.city, b.city)
    score += date_score(a.date, b.date)
    if a.address and b.address:
        if a.address == b.address:
            score += 28
        elif a.address.split()[0] != b.address.split()[0]:
            score -= 10
    if a.reference and a.reference == b.reference:
        score += 95
    return score


def scored_pairs(register_a, register_b):
    b_rows = list(register_b)
    index = CandidateIndex(b_rows)
    profiles = {row["record_id"]: Profile.from_row(row) for row in b_rows}
    del b_rows
    for a_row in register_a:
        a = Profile.from_row(a_row)
        for b_id in sorted(index.find(a_row)):
            yield a_row["record_id"], b_id, pair_score(a, profiles[b_id])
