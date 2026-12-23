"""Deterministic synthetic data: long-tail merchants and noisy statement descriptors.

Used only to make the tables large enough that index choices matter, and to produce a
realistic traffic log. Nothing here is loaded in production.
"""

import random
from collections.abc import Iterator

ADJECTIVES = """GOLDEN SILVER BLUE RED GREEN URBAN RUSTIC HAPPY LUCKY ROYAL NORTH SOUTH EAST WEST
CENTRAL GRAND LITTLE BIG OLD NEW SUNNY MAPLE OAK CEDAR PINE RIVER LAKE HARBOR VALLEY MOUNTAIN
PRAIRIE COASTAL VILLAGE CORNER MAIN FIRST UNION LIBERTY PIONEER HERITAGE MODERN CLASSIC FAMILY
BROTHERS SISTERS TWIN TRIPLE DOUBLE PRIME ROYAL NOBLE HONEST FRIENDLY QUICK SPEEDY EXPRESS DAILY
MORNING EVENING MIDNIGHT SUNRISE SUNSET""".split()

NOUNS = """FORK SPOON KETTLE BEAN LEAF GRAIN LOAF CRUST OLIVE PEPPER GARDEN ORCHARD MEADOW ANCHOR
LANTERN COMPASS WHEEL GEAR HAMMER NAIL BRUSH CANVAS THREAD NEEDLE PAGE INK QUILL CROWN FOX
BEAR WOLF OWL HAWK HERON OTTER BISON ELK MOOSE CRANE FALCON RAVEN SPARROW ROBIN TIGER LION
PEACH APPLE CHERRY LEMON LIME MANGO FIG PLUM BERRY MINT SAGE THYME BASIL ROSEMARY""".split()

# Business type -> category slug. Types avoid tokens the normalizer treats specially.
TYPES = [
    ("DINER", "restaurants"),
    ("GRILL", "restaurants"),
    ("BISTRO", "restaurants"),
    ("KITCHEN", "restaurants"),
    ("TAVERN", "restaurants"),
    ("CANTINA", "restaurants"),
    ("PIZZERIA", "restaurants"),
    ("NOODLE BAR", "restaurants"),
    ("TAQUERIA", "restaurants"),
    ("CAFE", "coffee"),
    ("ROASTERS", "coffee"),
    ("ESPRESSO", "coffee"),
    ("TEA HOUSE", "coffee"),
    ("BAKERY", "fast-food"),
    ("DONUTS", "fast-food"),
    ("BURGERS", "fast-food"),
    ("CHICKEN", "fast-food"),
    ("SUBS", "fast-food"),
    ("MARKET", "groceries"),
    ("GROCERY", "groceries"),
    ("DELI", "groceries"),
    ("BODEGA", "groceries"),
    ("FARM STAND", "groceries"),
    ("PHARMACY", "pharmacy"),
    ("DRUGS", "pharmacy"),
    ("CLINIC", "pharmacy"),
    ("FUEL", "gas-and-auto"),
    ("AUTO REPAIR", "gas-and-auto"),
    ("TIRE", "gas-and-auto"),
    ("CAR WASH", "gas-and-auto"),
    ("PARKING", "gas-and-auto"),
    ("INN", "hotels"),
    ("LODGE", "hotels"),
    ("MOTOR LODGE", "hotels"),
    ("YOGA", "fitness"),
    ("GYM", "fitness"),
    ("CROSSFIT", "fitness"),
    ("PILATES", "fitness"),
    ("HARDWARE", "home-improvement"),
    ("LUMBER", "home-improvement"),
    ("PLUMBING", "home-improvement"),
    ("BOUTIQUE", "clothing"),
    ("APPAREL", "clothing"),
    ("OUTFITTERS", "clothing"),
    ("BOOKS", "retail"),
    ("TOYS", "retail"),
    ("GIFTS", "retail"),
    ("FLORIST", "retail"),
    ("CINEMA", "entertainment"),
    ("ARCADE", "entertainment"),
    ("BOWL", "entertainment"),
]

PROCESSOR_NOISE = ["SQ *", "TST* ", "PAYPAL *", "PY *", "TOAST*", "", "", "", "", ""]

# (city, state) pairs that are all present in enrichment/fixtures/us_cities.txt.
CITIES = [
    ("NEW YORK", "NY"),
    ("BROOKLYN", "NY"),
    ("QUEENS", "NY"),
    ("JERSEY CITY", "NJ"),
    ("BOSTON", "MA"),
    ("PHILADELPHIA", "PA"),
    ("WASHINGTON", "DC"),
    ("CHICAGO", "IL"),
    ("AUSTIN", "TX"),
    ("DALLAS", "TX"),
    ("HOUSTON", "TX"),
    ("DENVER", "CO"),
    ("PHOENIX", "AZ"),
    ("SEATTLE", "WA"),
    ("PORTLAND", "OR"),
    ("SAN FRANCISCO", "CA"),
    ("OAKLAND", "CA"),
    ("LOS ANGELES", "CA"),
    ("SAN DIEGO", "CA"),
    ("LAS VEGAS", "NV"),
    ("MIAMI", "FL"),
    ("ORLANDO", "FL"),
    ("ATLANTA", "GA"),
    ("NASHVILLE", "TN"),
    ("CHARLOTTE", "NC"),
    ("MINNEAPOLIS", "MN"),
    ("DETROIT", "MI"),
    ("COLUMBUS", "OH"),
    ("SALT LAKE CITY", "UT"),
    ("KANSAS CITY", "MO"),
]

JUNK_TEMPLATES = [
    "POS DEBIT {n4}",
    "CHECK {n4}",
    "ATM WITHDRAWAL {n6}",
    "ONLINE TRANSFER TO SAVINGS",
    "INTEREST PAYMENT",
    "MONTHLY MAINTENANCE FEE",
    "WIRE TRANSFER FEE",
    "CASH DEPOSIT {n6}",
    "VENMO CASHOUT {n6}",
    "MOBILE DEPOSIT {n6}",
    "OVERDRAFT FEE",
    "FOREIGN TRANSACTION FEE",
    "{adj} {noun} {type2} {city} {st}",
    "{adj} {noun} {type2}",
]

# Types used only for junk, so junk local businesses do not collide with generated merchants.
JUNK_TYPES = ["NAILS", "BARBER", "LAUNDROMAT", "DRY CLEANERS", "TATTOO", "VAPE", "SMOKE SHOP"]


def merchant_names(count: int, seed: int) -> Iterator[tuple[str, str]]:
    """Yield `count` unique (name, category_slug) pairs, deterministically for a seed."""
    rng = random.Random(seed)
    combos = [(a, n, t) for a in ADJECTIVES for n in NOUNS for t in TYPES]
    rng.shuffle(combos)
    for adj, noun, (typ, cat) in combos[:count]:
        yield f"{adj} {noun} {typ}", cat


def aliases_for(name: str, rng: random.Random) -> list[str]:
    """Statement forms of a name: as-is, with a legal suffix, truncated, and vowel-dropped."""
    words = name.split()
    out = [name, f"{name} {rng.choice(['INC', 'LLC', 'CO'])}"]
    if len(words) >= 3:
        out.append(" ".join(words[:-1]))
    out.append(" ".join(w[0] + "".join(c for c in w[1:] if c not in "AEIOU") for w in words))
    seen: list[str] = []
    for a in out:
        if a not in seen and a != "":
            seen.append(a)
    return seen


def noisy_descriptor(alias: str, rng: random.Random, cities: list[tuple[str, str]]) -> str:
    """Dress an alias up the way it appears on a statement. Every addition is one the
    normalizer strips, so `normalize(noisy_descriptor(a)).text == a`."""
    parts = [rng.choice(PROCESSOR_NOISE)]
    body = alias
    casing = rng.random()
    if casing < 0.25:
        body = alias.title()
    elif casing < 0.35:
        body = alias.lower()
    parts.append(body)
    if rng.random() < 0.35:
        parts.append(f" #{rng.randint(1, 9999)}")
    if rng.random() < 0.15:
        parts.append(f" F{rng.randint(10000, 99999)}")
    if rng.random() < 0.3:
        parts.append(
            rng.choice(
                [
                    f" {rng.randint(200, 999)}{rng.randint(200, 999)}{rng.randint(1000, 9999)}",
                    f" ({rng.randint(200, 999)}) {rng.randint(200, 999)}-{rng.randint(1000, 9999)}",
                    f" {rng.randint(200, 999)}-{rng.randint(200, 999)}-{rng.randint(1000, 9999)}",
                ]
            )
        )
    if rng.random() < 0.6 and cities:
        city, st = rng.choice(cities)
        parts.append(f" {city} {st}" if rng.random() < 0.8 else f" {st}")
    return "".join(parts)


def junk_descriptor(rng: random.Random) -> str:
    template = rng.choice(JUNK_TEMPLATES)
    city, st = rng.choice(CITIES)
    return template.format(
        n4=rng.randint(1000, 9999),
        n6=rng.randint(100000, 999999),
        adj=rng.choice(ADJECTIVES),
        noun=rng.choice(NOUNS),
        type2=rng.choice(JUNK_TYPES),
        city=city,
        st=st,
    )
