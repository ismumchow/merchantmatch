import io
import json

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_seed_only_precision_floor():
    call_command("seed_catalog", verbosity=0)
    out = io.StringIO()
    call_command("evaluate", json=True, stdout=out)
    report = json.loads(out.getvalue())
    assert report["total"] >= 200
    assert report["null_cases"] >= 25
    assert report["precision"] >= 0.90, report["failures"]
    assert report["recall"] >= 0.80, report["failures"]
