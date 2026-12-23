"""Turn a raw card descriptor into match text plus an extracted location.

Pure functions, no database. The order of steps matters and is documented inline.
"""

import re
import unicodedata
from dataclasses import dataclass

from . import rules

_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class Normalized:
    text: str
    city: str | None
    state: str | None
    tokens_removed: tuple[str, ...]


# Latin letters with no Unicode decomposition, spelled the way statements spell them.
_LATIN_FALLBACK = str.maketrans(
    {
        "Ø": "O",
        "ø": "o",
        "Æ": "AE",
        "æ": "ae",
        "Œ": "OE",
        "œ": "oe",
        "ß": "SS",
        "Ð": "D",
        "ð": "d",
        "Þ": "TH",
        "þ": "th",
        "Ł": "L",
        "ł": "l",
        "Đ": "D",
        "đ": "d",
    }
)
_ZIP = re.compile(r"^\d{5}(?:-\d{4})?$")


def _fold(raw: str) -> str:
    decomposed = unicodedata.normalize("NFKD", raw.translate(_LATIN_FALLBACK))
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    # Anything still outside ASCII (CJK, symbols) carries no matchable signal.
    ascii_only = stripped.encode("ascii", "ignore").decode()
    return _WS.sub(" ", ascii_only.upper()).strip()


def _strip_prefixes(text: str, removed: list[str]) -> str:
    # Processor prefixes first so nested forms ("PAYPAL *UBER *TRIP") still reach the
    # platform table.
    for pattern in rules.PROCESSOR_PREFIXES:
        m = pattern.match(text)
        if m:
            removed.append(m.group(0))
            text = text[m.end() :]
            break
    for pattern, canonical in rules.PLATFORM_PREFIXES:
        m = pattern.match(text)
        if m:
            removed.append(m.group(0).strip())
            text = canonical + text[m.end() :]
            break
    return text


def _strip_domains(text: str, removed: list[str]) -> str:
    tokens = text.split()
    kept: list[str] = []
    for i, tok in enumerate(tokens):
        if rules.DOMAIN_TOKEN.search(tok):
            if i == 0:
                # The merchant *is* the domain (BOOKING.COM): keep the stem.
                stem = re.sub(r"^(?:HTTPS?(?:://)?)?(?:WWW\.)?", "", tok).split(".")[0]
                removed.append(tok)
                if stem:
                    kept.append(stem)
            else:
                removed.append(tok)
        else:
            kept.append(tok)
    return " ".join(kept)


def _strip_pattern(pattern: re.Pattern[str], text: str, removed: list[str]) -> str:
    def _record(m: re.Match[str]) -> str:
        removed.append(m.group(0).strip())
        return " "

    return pattern.sub(_record, text)


def _extract_location(text: str, removed: list[str]) -> tuple[str, str | None, str | None]:
    tokens = text.split()
    # "BROOKLYN NY 11201": a zip after the state is part of the location, not an ID.
    if len(tokens) >= 2 and _ZIP.match(tokens[-1]) and tokens[-2] in rules.US_STATES:
        removed.append(tokens.pop())
    if not tokens or tokens[-1] not in rules.US_STATES:
        return " ".join(tokens), None, None
    state = tokens[-1]
    body = tokens[:-1]
    cities = rules.load_cities()
    city = None
    for n in (3, 2, 1):
        if len(body) >= n:
            candidate = " ".join(body[-n:])
            if candidate in cities:
                city = candidate
                body = body[:-n]
                break
    if state in rules.AMBIGUOUS_STATES and city is None:
        # "ACME TRADING CO" is a company suffix, not Colorado.
        return text, None, None
    if city:
        removed.append(city)
    removed.append(state)
    return " ".join(body), city, state


_ALPHA_THEN_DIGITS = re.compile(r"^([A-Z]{3,})(\d{5,})$")
_NON_ALNUM = re.compile(r"[^A-Z0-9]")


def _looks_like_txn_id(tok: str) -> bool:
    core = _NON_ALNUM.sub("", tok)
    if not core:
        return False
    if core.isdigit():
        # "32784", "12-34567-89012"
        return len(core) >= rules.NUMERIC_MIN_LEN
    digits = sum(ch.isdigit() for ch in core)
    letters = sum(ch.isalpha() for ch in core)
    return digits >= 2 and letters >= 1 and len(core) >= rules.TXN_ID_MIN_LEN


def _strip_txn_ids(text: str, removed: list[str]) -> str:
    kept = []
    for tok in text.split():
        glued = _ALPHA_THEN_DIGITS.match(tok)
        if glued:
            # "BESTBUYCOM806543210987": a name with the reference number glued on.
            kept.append(glued.group(1))
            removed.append(glued.group(2))
        elif _looks_like_txn_id(tok):
            removed.append(tok)
        else:
            kept.append(tok)
    return " ".join(kept)


def _cleanup(text: str) -> str:
    tokens = [t for t in text.split() if t.strip(rules.EDGE_PUNCT)]
    return _WS.sub(" ", " ".join(tokens)).strip(rules.EDGE_PUNCT).strip()


def normalize(raw: str) -> Normalized:
    removed: list[str] = []
    text = _fold(raw or "")
    text = _strip_prefixes(text, removed)
    # Any remaining '*' is a field separator ("Audible*AB12CD3EF", "ATT*BILL PAYMENT").
    text = text.replace("*", " ")
    text = _strip_domains(text, removed)
    text = _strip_pattern(rules.PHONE, text, removed)
    text = _strip_pattern(rules.STORE_NUMBER, text, removed)
    text = _WS.sub(" ", text).strip()
    text, city, state = _extract_location(text, removed)
    text = _strip_txn_ids(text, removed)
    text = _cleanup(text)
    return Normalized(text=text, city=city, state=state, tokens_removed=tuple(removed))
