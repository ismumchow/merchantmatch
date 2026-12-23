"""Pattern tables for the descriptor normalizer.

Kept separate from the pipeline so the rules read as data and are easy to extend.
Everything here operates on text that has already been upper-cased and ASCII-folded.
"""

import re
from functools import lru_cache
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# Prefixes that identify the payment processor, not the merchant. Dropped.
PROCESSOR_PREFIXES: list[re.Pattern[str]] = [
    re.compile(p)
    for p in (
        r"^SQ \*",
        r"^SQ\*",
        r"^TST\* ?",
        r"^PAYPAL \*",
        r"^PP\*",
        r"^CKE\*",
        r"^SP \*",
        r"^IC\*",
        r"^WL \*",
        r"^PY \*",
        r"^TOAST\*",
    )
]

# Prefixes that identify the merchant of record (the entity that charged the card).
# Replaced with a canonical token that stays in the match text.
PLATFORM_PREFIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(p), canon)
    for p, canon in (
        (r"^AMZN MKTP US\*?\s*", "AMAZON "),
        (r"^AMAZON\.COM\*?\s*", "AMAZON "),
        (r"^AMZN\.COM(?:/BILL)?\s*", "AMAZON "),
        (r"^UBER ?\*\s*", "UBER "),
        (r"^LYFT ?\*\s*", "LYFT "),
        (r"^DD \*DOORDASH\s*", "DOORDASH "),
        (r"^DD \*\s*", "DOORDASH "),
        (r"^DOORDASH\*\s*", "DOORDASH "),
        (r"^APPLE\.COM/BILL\s*", "APPLE "),
        (r"^GOOGLE \*\s*", "GOOGLE "),
        (r"^NETFLIX\.COM\s*", "NETFLIX "),
    )
]

# A token that is a URL or domain (support links, billing pages).
# `HTTPSINSTACAR` is a URL truncated by the card network; still a URL.
DOMAIN_TOKEN = re.compile(r"(?:^HTTPS?|WWW\.|\.COM\b|\.NET\b|\.ORG\b|\.CO/|\bG\.CO/)")

PHONE = re.compile(r"(?<!\d)(?:1[-. ]?)?\(?\d{3}\)?[-. ]?\d{3}[-. ]?\d{4}(?!\d)")

STORE_NUMBER = re.compile(r"(?:#\s?\d+|\bSTORE\s?#?\d+\b|\bST\s?#?\d+\b)")

US_STATES: frozenset[str] = frozenset(
    """AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ
    NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC PR""".split()
)

# State codes that are also common English words or abbreviations ("TRADING CO", "DINE IN").
# These only count as a state when a known city precedes them.
AMBIGUOUS_STATES: frozenset[str] = frozenset("CO IN OR ME OK HI DE".split())

# Transaction-ID-looking tokens: mixed letters+digits, or long runs of digits.
TXN_ID_MIN_LEN = 5
NUMERIC_MIN_LEN = 4

EDGE_PUNCT = " *-#.,/:;|"


@lru_cache(maxsize=1)
def load_cities() -> frozenset[str]:
    with open(FIXTURES / "us_cities.txt", encoding="utf-8") as fh:
        return frozenset(line.strip().upper() for line in fh if line.strip())
