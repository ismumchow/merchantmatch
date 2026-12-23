import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from enrichment.models import EnrichmentRequest
from enrichment.services import prepare
from merchants.models import MerchantAlias
from merchants.synthetic import CITIES, junk_descriptor, noisy_descriptor


class Command(BaseCommand):
    help = "Generate a realistic enrichment log by running noisy descriptors through the pipeline."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=100000)
        parser.add_argument("--days", type=int, default=60)
        parser.add_argument("--junk-rate", type=float, default=0.12)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--chunk", type=int, default=5000)

    def handle(self, *args, **options):
        rng = random.Random(options["seed"])
        aliases = list(
            MerchantAlias.objects.exclude(merchant__slug__startswith="syn-").values_list(
                "alias", flat=True
            )
        )
        if not aliases:
            self.stderr.write("No catalog aliases found. Run seed_catalog first.")
            return
        now = timezone.now()
        window = timedelta(days=options["days"])
        total = matched = 0
        rows: list[EnrichmentRequest] = []

        for _ in range(options["count"]):
            if rng.random() < options["junk_rate"]:
                raw = junk_descriptor(rng)
            else:
                raw = noisy_descriptor(rng.choice(aliases), rng, CITIES)
            created_at = now - window * rng.random()
            row = prepare(raw[:255], created_at=created_at)
            rows.append(row)
            total += 1
            matched += row.method in EnrichmentRequest.MATCHED_METHODS
            if len(rows) >= options["chunk"]:
                EnrichmentRequest.objects.bulk_create(rows)
                rows = []
                if options["verbosity"] >= 1:
                    self.stdout.write(f"  {total} rows, match rate {matched / total:.3f}")
        if rows:
            EnrichmentRequest.objects.bulk_create(rows)

        if options["verbosity"] >= 1:
            self.stdout.write(f"Generated {total} requests; match rate {matched / total:.3f}.")
