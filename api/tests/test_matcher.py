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
