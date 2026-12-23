import random

import pytest
from django.contrib.postgres.search import TrigramSimilarity
from django.core.management import call_command

from enrichment.models import EnrichmentRequest
from enrichment.normalizer import normalize
from merchants.models import Merchant, MerchantAlias
from merchants.synthetic import merchant_names, noisy_descriptor


def test_names_are_deterministic():
    assert list(merchant_names(5, 1)) == list(merchant_names(5, 1))
    assert list(merchant_names(5, 1)) != list(merchant_names(5, 2))


def test_noisy_descriptor_normalizes_back():
    rng = random.Random(0)
    for _ in range(200):
        d = noisy_descriptor("BLUE BOTTLE COF", rng, [("BROOKLYN", "NY"), ("AUSTIN", "TX")])
        assert normalize(d).text == "BLUE BOTTLE COF", d


@pytest.mark.django_db
def test_generate_merchants_skips_lookalikes(catalog):
    call_command("generate_merchants", count=200, seed=1, verbosity=0)
    assert Merchant.objects.filter(slug__startswith="syn-").count() >= 150
    lookalikes = (
        MerchantAlias.objects.filter(merchant__slug__startswith="syn-")
        .annotate(s=TrigramSimilarity("alias", "BLUE BOTTLE COFFEE"))
        .filter(s__gt=0.6)
    )
    assert not lookalikes.exists(), list(lookalikes.values_list("alias", "s"))


@pytest.mark.django_db
def test_generate_traffic_spreads_dates(catalog):
    call_command("generate_traffic", count=300, days=10, junk_rate=0.2, seed=1, verbosity=0)
    qs = EnrichmentRequest.objects.all()
    assert qs.count() == 300
    span = qs.latest("created_at").created_at - qs.earliest("created_at").created_at
    assert span.days >= 7
    assert qs.filter(method="unmatched").count() >= 30
    assert qs.filter(method__in=["exact", "trigram"]).count() >= 150


def test_aliases_are_realistic_truncations_not_initials():
    from merchants.synthetic import aliases_for

    aliases = aliases_for("GOLDEN FORK DINER", random.Random(0))
    assert "GOLDEN FORK DINER" in aliases
    assert "GOLDEN FORK" in aliases  # statement truncation drops the trailing word
    assert all(len(a.replace(" ", "")) >= 6 for a in aliases), aliases  # no "GOLDEN FD" magnets
