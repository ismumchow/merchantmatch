import pytest
from django.core.management import call_command

from enrichment.normalizer import normalize
from merchants.models import Category, Merchant, MerchantAlias


@pytest.mark.django_db
def test_seed_catalog_is_idempotent_and_normalized():
    call_command("seed_catalog", verbosity=0)
    n_m, n_a = Merchant.objects.count(), MerchantAlias.objects.count()
    assert n_m >= 300
    assert n_a >= 2 * n_m
    assert Category.objects.count() == 20
    call_command("seed_catalog", verbosity=0)
    assert (Merchant.objects.count(), MerchantAlias.objects.count()) == (n_m, n_a)
    # An alias the normalizer would rewrite can never be hit by the exact tier.
    for alias in MerchantAlias.objects.values_list("alias", flat=True):
        assert normalize(alias).text == alias, alias
