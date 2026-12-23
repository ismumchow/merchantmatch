import random

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from merchants.models import Category, Merchant, MerchantAlias
from merchants.synthetic import aliases_for, merchant_names

LOOKALIKE_THRESHOLD = 0.6


class Command(BaseCommand):
    help = "Generate synthetic long-tail merchants so the catalog is large enough to tune against."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=50000)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--chunk", type=int, default=2000)

    def handle(self, *args, **options):
        rng = random.Random(options["seed"])
        existing_aliases = set(MerchantAlias.objects.values_list("alias", flat=True))
        start = Merchant.objects.filter(slug__startswith="syn-").count()
        categories: dict[str, Category] = {}
        created = rejected = 0

        batch: list[tuple[str, str, list[str]]] = []
        for name, cat_slug in merchant_names(options["count"], options["seed"]):
            aliases = [a for a in aliases_for(name, rng) if a not in existing_aliases]
            if aliases:
                batch.append((name, cat_slug, aliases))
                existing_aliases.update(aliases)
            if len(batch) >= options["chunk"]:
                c, r = self._flush(batch, categories, start + created)
                created, rejected = created + c, rejected + r
                batch = []
        if batch:
            c, r = self._flush(batch, categories, start + created)
            created, rejected = created + c, rejected + r

        if options["verbosity"] >= 1:
            self.stdout.write(
                f"Generated {created} synthetic merchants "
                f"({rejected} rejected as look-alikes of real aliases)."
            )

    def _lookalikes(self, candidates: list[str]) -> set[str]:
        """Candidates whose trigram similarity to a *real* (curated) alias exceeds the threshold.

        Compared against the curated catalog only: that is the set synthetic merchants must
        not shadow, and it is small enough (about a thousand rows) that a semi-join with
        similarity() stays fast while the synthetic tables grow.
        """
        with connection.cursor() as cur:
            cur.execute(
                """
                WITH real_aliases AS (
                    SELECT a.alias
                    FROM merchants_merchantalias a
                    JOIN merchants_merchant m ON m.id = a.merchant_id
                    WHERE m.slug NOT LIKE 'syn-%%'
                )
                SELECT c FROM unnest(%s::text[]) AS c
                WHERE EXISTS (
                    SELECT 1 FROM real_aliases r WHERE similarity(r.alias, c) > %s
                )
                """,
                [candidates, LOOKALIKE_THRESHOLD],
            )
            return {row[0] for row in cur.fetchall()}

    @transaction.atomic
    def _flush(self, batch, categories, offset) -> tuple[int, int]:
        all_aliases = [a for _, _, aliases in batch for a in aliases]
        bad = self._lookalikes(all_aliases)
        keep = [item for item in batch if not any(a in bad for a in item[2])]
        for _, cat_slug, _ in keep:
            if cat_slug not in categories:
                categories[cat_slug], _ = Category.objects.get_or_create(
                    slug=cat_slug, defaults={"name": cat_slug.replace("-", " ").title()}
                )
        merchants = [
            Merchant(name=name.title(), slug=f"syn-{offset + i + 1}", category=categories[cat_slug])
            for i, (name, cat_slug, _) in enumerate(keep)
        ]
        Merchant.objects.bulk_create(merchants)
        MerchantAlias.objects.bulk_create(
            [
                MerchantAlias(merchant=m, alias=a, source=MerchantAlias.Source.SEED)
                for m, (_, _, aliases) in zip(merchants, keep, strict=True)
                for a in aliases
            ]
        )
        return len(keep), len(batch) - len(keep)
