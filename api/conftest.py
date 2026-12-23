import pytest
from rest_framework.test import APIClient

from merchants.models import Category, Merchant, MerchantAlias


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def catalog(db):
    """A small, realistic catalog. Returns slug -> Merchant."""
    cats = {
        slug: Category.objects.create(name=name, slug=slug)
        for slug, name in [
            ("coffee", "Coffee"),
            ("rideshare", "Rideshare"),
            ("streaming", "Streaming"),
            ("groceries", "Groceries"),
        ]
    }
    spec = [
        (
            "Blue Bottle Coffee",
            "blue-bottle-coffee",
            "coffee",
            ["BLUE BOTTLE COFFEE", "BLUE BOTTLE COF"],
        ),
        ("Uber", "uber", "rideshare", ["UBER TRIP", "UBER"]),
        ("Uber Eats", "uber-eats", "rideshare", ["UBER EATS"]),
        ("Spotify", "spotify", "streaming", ["SPOTIFY", "SPOTIFY USA"]),
        ("Trader Joe's", "trader-joes", "groceries", ["TRADER JOES", "TRADER JOE'S"]),
        # Chipotle deliberately precedes DoorDash so an id tie-break would pick Chipotle.
        ("Chipotle Mexican Grill", "chipotle-mexican-grill", "groceries", ["CHIPOTLE"]),
        ("DoorDash", "doordash", "groceries", ["DOORDASH"]),
        # name ends in a word that is also a US city (Mobile, AL)
        ("Mint Mobile", "mint-mobile", "streaming", ["MINT MOBILE"]),
    ]
    out = {}
    for name, slug, cat, aliases in spec:
        m = Merchant.objects.create(name=name, slug=slug, category=cats[cat])
        MerchantAlias.objects.bulk_create([MerchantAlias(merchant=m, alias=a) for a in aliases])
        out[slug] = m
    return out


@pytest.fixture
def api_key(db):
    from core.models import ApiKey

    return ApiKey.generate("test")


@pytest.fixture
def auth_client(api_key):
    _, plaintext = api_key
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=plaintext)
    return client
