import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from enrichment.matcher import match


@pytest.mark.django_db
def test_exact_alias_hit(catalog):
    r = match("BLUE BOTTLE COF")
    assert r.merchant == catalog["blue-bottle-coffee"]
    assert (r.method, r.confidence, r.matched_alias) == ("exact", 1.0, "BLUE BOTTLE COF")


@pytest.mark.django_db
def test_empty_text_is_unmatched_without_queries(catalog):
    with CaptureQueriesContext(connection) as ctx:
        r = match("")
    assert r.method == "unmatched" and r.merchant is None and len(ctx) == 0


@pytest.mark.django_db
def test_trigram_fuzzy_hit(catalog):
    r = match("BLUE BOTTL COFFEE")
    assert r.merchant == catalog["blue-bottle-coffee"]
    assert r.method == "trigram" and 0.45 <= r.confidence < 1.0


@pytest.mark.django_db
def test_below_threshold_is_unmatched(catalog):
    r = match("ZZZZ QQQQ")
    assert r.method == "unmatched" and r.merchant is None and r.confidence == 0.0


@pytest.mark.django_db(transaction=True)
def test_similarity_threshold_applied_per_connection(settings):
    settings.MATCH_SIMILARITY_THRESHOLD = 0.35
    connection.close()  # force connection_created to fire again
    with connection.cursor() as cur:
        cur.execute("SHOW pg_trgm.similarity_threshold")
        assert float(cur.fetchone()[0]) == pytest.approx(0.35)
