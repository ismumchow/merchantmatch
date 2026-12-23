# Merchant Match

[![CI](https://github.com/ismumchow/merchantmatch/actions/workflows/ci.yml/badge.svg)](https://github.com/ismumchow/merchantmatch/actions/workflows/ci.yml)

Transaction enrichment API. Card networks hand banks and fintechs raw descriptor strings
like `SQ *BLUE BOTTLE COF 4155551234 CA` or `AMZN Mktp US*2K4FJ8`. Customers don't
recognise them, which drives "what is this charge?" support contacts and disputes.
Merchant Match turns a raw descriptor into a clean merchant name, a category and a
location, with a confidence score and a record of how it got there.

```
POST /api/v1/enrich/   {"descriptor": "SQ *BLUE BOTTLE COF 4155551234 CA"}

{
  "raw_descriptor":        "SQ *BLUE BOTTLE COF 4155551234 CA",
  "normalized_descriptor": "BLUE BOTTLE COF",
  "tokens_removed":        ["SQ *", "4155551234", "CA"],
  "merchant":  {"id": 3, "name": "Blue Bottle Coffee", "slug": "blue-bottle-coffee", "category": "Coffee"},
  "location":  {"city": null, "state": "CA"},
  "method":    "exact",
  "confidence": 1.0,
  "latency_ms": 2
}
```

**Stack:** Django 5 + Django REST Framework, PostgreSQL 16 with `pg_trgm`, React 18 +
TypeScript dashboard (Vite, TanStack Query, Recharts), AWS CDK (Python) for Aurora
Serverless v2 + Fargate, GitHub Actions.

## How matching works

```
raw descriptor
   │
   ▼  normalize()            pure Python, table-driven rules, no database
   │   • ASCII-fold, uppercase
   │   • processor prefixes dropped        SQ *, TST*, PAYPAL *, …
   │   • platform prefixes canonicalised   AMZN Mktp US* → AMAZON, UBER * → UBER …
   │   • URLs, phone numbers, store numbers, reference codes removed
   │   • trailing CITY ST [ZIP] extracted (city only if it is a known US city)
   ▼
"BLUE BOTTLE COF"  + city/state
   │
   ├─ tier 1  exact alias       B-tree on merchants_merchantalias.alias   → confidence 1.0
   │          (also tries the phrase with the city re-attached: "MINT MOBILE")
   ├─ tier 2  trigram           alias % text on a GIN gin_trgm_ops index,
   │          ranked by similarity; the alias that is the *leading phrase*
   │          of the text wins ("DOORDASH CHIPOTLE" is a DoorDash charge)  → confidence = similarity
   │          (a leading-phrase hit reports at least 0.45, the accept threshold)
   └─ tier 3  unmatched                                                     → confidence 0
   │
   ▼
one EnrichmentRequest row per call  ──►  dashboard stats, catalog-gap view
   │
   └─ POST /enrich/{id}/confirm/  a human maps a gap to a merchant: the normalized text
      becomes a learned alias and every logged request with that text is backfilled.
```

The labelling convention is the one card issuers use: the merchant is whoever charged the
card. A DoorDash order for Chipotle resolves to DoorDash.

## Match quality

Measured with `python manage.py evaluate` over a held-out corpus of 414 statement lines
(382 with an expected merchant, 32 that should resolve to nothing: bank fees, ATM
withdrawals, local businesses not in any catalog). Precision is "of the matches we claimed,
how many were right"; recall is "of the merchants we should have found, how many we did".

| catalog loaded | precision | recall |
|---|---:|---:|
| curated only (422 merchants, 996 aliases), what CI asserts (floor 0.90 / 0.80) | 1.000 | 0.997 |
| curated + 50K synthetic long-tail merchants (159,595 aliases), measured at `dc25b68` | 0.985 | 0.997 |

The gap between the two rows is the honest cost of a big catalog: six of the 32 "should be
nothing" lines (`SUNRISE DINER`, `VILLAGE VET CLINIC`, …) fuzzy-match a synthetic
long-tail merchant that happens to look like them. On generated traffic (500K requests,
12% junk) the end-to-end match rate is **90.5%**.

## Performance

Measured on 159,595 aliases and 500,000 logged requests. Full plans in
[`docs/performance.md`](docs/performance.md).

| query | before | after | change |
|---|---:|---:|---|
| fuzzy alias lookup (`alias % text`) | 508.6 ms, seq scan | 5.1 ms, GIN bitmap scan | `gin_trgm_ops` index |
| request log, page 5,001 | 210.3 ms, `OFFSET 250000` | 0.27 ms | keyset `(created_at, id) < (…)` on the composite index |
| top unmatched descriptors | 26.1 ms, heap-bound | 7.7 ms, index-only | covering partial index `… INCLUDE (id) WHERE method = 'unmatched'` |

The notebook also records why `word_similarity` was *not* adopted (its operator skipped
the index), how the `%` threshold was chosen, and one index that measured as useless
(`(method, created_at)` for a `created_at` range) and was replaced.

## Dashboard

| | |
|---|---|
| ![Overview](docs/screenshots/overview-light.png) | ![Requests](docs/screenshots/requests-light.png) |
| **Overview**: match rate, volume, latency, 30-day trend, breakdown by method | **Requests**: the log, newest first, cursor-paged |
| ![Catalog gaps](docs/screenshots/unmatched-light.png) | ![Try it](docs/screenshots/try-light.png) |
| **Catalog gaps**: unmatched descriptors ranked by frequency, with a map-to-merchant action | **Try it**: paste descriptors, see what the normalizer removed and what matched |

Light and dark themes follow the OS setting.

## Quickstart

Requires Docker, Python 3.11+ and Node 20+.

```bash
make up                 # Postgres 16 in Docker (localhost:5432)
make install            # Python venv + deps into api/.venv
make migrate            # schema, pg_trgm extension, indexes
make seed               # curated catalog: 422 merchants, 996 aliases
cd api && .venv/bin/python manage.py create_api_key --name dev   # prints the key once
make run                # API on http://localhost:8000
make dashboard          # dashboard on http://localhost:5173 (proxies /api to :8000)
```

Optional, to make the tables big enough for the performance notebook (10 to 40 minutes):

```bash
cd api
.venv/bin/python manage.py generate_merchants --count 50000
.venv/bin/python manage.py generate_traffic --count 500000
.venv/bin/python manage.py evaluate
```

Or run the production image (API + built dashboard, gunicorn + WhiteNoise):

```bash
docker build -f api/Dockerfile -t merchantmatch .
docker run --rm -p 8000:8000 \
  -e DATABASE_URL=postgres://merchantmatch:merchantmatch@host.docker.internal:5432/merchantmatch \
  merchantmatch
```

## API

All routes are under `/api/v1/` and require an `X-Api-Key` header, except `/health/`.

| method | path | what it does |
|---|---|---|
| `GET` | `/health/` | DB connectivity check (no key) |
| `GET` | `/whoami/` | name and prefix of the calling key |
| `POST` | `/enrich/` | `{descriptor, amount?}` → enriched result (logged) |
| `POST` | `/enrich/batch/` | `{descriptors: [...]}` up to 100, same order back |
| `POST` | `/enrich/{id}/confirm/` | `{merchant_id}`: learn the alias, backfill matching requests |
| `GET` | `/merchants/` | keyset-paged catalog; `?q=` does a trigram search |
| `GET` | `/merchants/{id}/` | merchant with its aliases |
| `GET` | `/requests/` | enrichment log, newest first; `?method=`, `?cursor=`, `?limit=` |
| `GET` | `/stats/overview/` | totals, match rate, by-method counts, avg and p95 latency; `?since=` |
| `GET` | `/stats/daily/` | per-day totals and match rate; `?days=` |
| `GET` | `/stats/unmatched/` | top unmatched normalized descriptors with counts |

List endpoints return `{"results": [...], "next_cursor": "..."|null}`. There is
deliberately no `count`: on a large log `COUNT(*)` is a full scan and `OFFSET` paging gets
slower with every page.

```bash
curl -s -X POST localhost:8000/api/v1/enrich/batch/ \
  -H "X-Api-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"descriptors": ["UBER *TRIP HELP.UBER.COM", "TST* JOES PIZZA #123 NEW YORK NY", "POS DEBIT 1234"]}'
```

## Infrastructure

[`infra/`](infra/) is an AWS CDK (Python) stack: a two-AZ VPC, Aurora PostgreSQL 16
Serverless v2 (0.5 to 2 ACU) in isolated subnets with generated credentials in Secrets
Manager, an ECS Fargate service running this repo's image behind an application load
balancer with the health check on `/api/v1/health/`, and a one-off task definition for
migrations. CI runs the stack's assertions and `cdk synth` against a dummy account. It is
verified, not deployed: an idle Aurora cluster still costs money.

## Development

```
make test        # pytest against the Docker Postgres (real pg_trgm, real plans)
make lint        # ruff check + format
make synth       # cdk synth (needs Node for the CDK CLI)
npm --prefix dashboard test
```

CI (`.github/workflows/ci.yml`) runs three jobs on every push: the API suite against a
`postgres:16` service container plus `ruff` and a migrations check, the dashboard's
lint / typecheck / vitest / build, and the CDK assertions + synth.

Repository layout:

```
api/          Django project: config/, core/ (auth, pagination), merchants/ (catalog),
              enrichment/ (normalizer, matcher, services, stats), tests/
dashboard/    Vite + React + TypeScript
infra/        AWS CDK stack and assertions
docs/         performance notebook, screenshots, design spec and plan
```
