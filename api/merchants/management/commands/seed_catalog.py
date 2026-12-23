import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from merchants.models import Category, Merchant, MerchantAlias

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "catalog.json"


class Command(BaseCommand):
    help = "Load (or refresh) the curated merchant catalog. Safe to run repeatedly."

    def handle(self, *args, **options):
        with open(FIXTURE, encoding="utf-8") as fh:
            data = json.load(fh)

        with transaction.atomic():
            categories = {}
            for cat in data["categories"]:
                obj, _ = Category.objects.update_or_create(
                    slug=cat["slug"], defaults={"name": cat["name"]}
                )
                categories[cat["slug"]] = obj

            created_m = created_a = 0
            for m in data["merchants"]:
                merchant, was_created = Merchant.objects.update_or_create(
                    slug=m["slug"],
                    defaults={
                        "name": m["name"],
                        "category": categories[m["category"]],
                        "city": m.get("city", ""),
                        "state": m.get("state", ""),
                    },
                )
                created_m += was_created
                for alias in m["aliases"]:
                    _, was_created = MerchantAlias.objects.get_or_create(
                        alias=alias,
                        defaults={"merchant": merchant, "source": MerchantAlias.Source.SEED},
                    )
                    created_a += was_created

        if options["verbosity"] >= 1:
            self.stdout.write(
                f"Catalog: {Merchant.objects.count()} merchants, "
                f"{MerchantAlias.objects.count()} aliases "
                f"({created_m} new merchants, {created_a} new aliases)."
            )
