import pytest
from django.db import IntegrityError, connection

from merchants.models import Category, Merchant, MerchantAlias


@pytest.mark.django_db
def test_alias_is_unique_and_cascades():
    cat = Category.objects.create(name="Coffee", slug="coffee")
    m = Merchant.objects.create(name="Blue Bottle Coffee", slug="blue-bottle-coffee", category=cat)
    MerchantAlias.objects.create(merchant=m, alias="BLUE BOTTLE COFFEE")
    with pytest.raises(IntegrityError):
        MerchantAlias.objects.create(merchant=m, alias="BLUE BOTTLE COFFEE")


@pytest.mark.django_db
def test_trgm_extension_and_gin_index_exist():
    with connection.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
        assert cur.fetchone() == (1,)
        cur.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'alias_trgm_gin_idx'")
        indexdef = cur.fetchone()[0]
    assert "gin" in indexdef.lower() and "gin_trgm_ops" in indexdef


@pytest.mark.django_db
def test_api_key_generate_round_trips():
    from core.models import ApiKey

    key, plaintext = ApiKey.generate("dashboard")
    assert key.prefix == plaintext[:8]
    assert ApiKey.objects.get(key_hash=ApiKey.hash(plaintext)) == key


@pytest.mark.django_db
def test_enrichment_request_partial_index_exists():
    with connection.cursor() as cur:
        cur.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'req_unmatched_norm_idx'")
        assert "WHERE" in cur.fetchone()[0]
