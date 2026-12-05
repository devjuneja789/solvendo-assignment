"""Read register CSVs and normalize company names."""

import csv
import re
import unicodedata


WORD = re.compile(r"[^\W_]+")
APOSTROPHES = str.maketrans("", "", "'’")
NAME_ABBREVIATIONS = {
    "bro": "brother",
    "bros": "brothers",
    "inds": "industries",
    "intl": "international",
    "mfg": "manufacturing",
}

# Match longer suffixes first so Private Ltd. and Pte. Ltd. stay intact.
LEGAL_SUFFIX_GROUPS = {
    "private limited": ("private ltd", "pvt limited", "pvt ltd"),
    "pte ltd": ("pte limited", "p t e l t d"),
    "limited": ("ltd", "l t d", "co ltd", "co limited", "company limited"),
    "llc": ("l l c", "limited liability company"),
    "incorporated": ("inc", "i n c"),
    "corporation": ("corp",),
    "plc": ("p l c", "public limited company"),
    "ltda": ("l t d a", "limitada"),
    "sa": ("s a",),
    "sarl": ("s a r l",),
    "gmbh": ("g m b h",),
    "ag": ("a g", "aktiengesellschaft"),
    "bv": ("b v",),
    "nv": ("n v",),
    "kk": ("k k", "kabushiki kaisha"),
    "fze": ("f z e", "free zone establishment"),
}
LEGAL_SUFFIXES = {
    tuple(form.split()): canonical
    for canonical, variants in LEGAL_SUFFIX_GROUPS.items()
    for form in (canonical, *variants)
}
SUFFIX_LENGTHS = sorted({len(suffix) for suffix in LEGAL_SUFFIXES}, reverse=True)


def normalize_name(name):
    """Return the full normalized name and its suffix-free variant."""
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    unaccented = "".join(char for char in decomposed if not unicodedata.combining(char))
    tokens = WORD.findall(unaccented.translate(APOSTROPHES).replace("&", " and "))
    tokens = [NAME_ABBREVIATIONS.get(token, token) for token in tokens]
    full_name = " ".join(tokens)

    for length in SUFFIX_LENGTHS:
        suffix = LEGAL_SUFFIXES.get(tuple(tokens[-length:]))
        if suffix is not None:
            if len(tokens) <= length:
                break
            base_name = " ".join(tokens[:-length])
            return f"{base_name} {suffix}", base_name

    return full_name, full_name


def read_register(path):
    with open(path, encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)
