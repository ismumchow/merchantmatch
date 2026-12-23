# Merchant Match: Design

Date: 2026-12-22

## Intent

Merchant Match is a transaction enrichment API. Card networks hand banks and
fintechs raw descriptor strings such as `SQ *BLUE BOTTLE COF 4155551234 CA`
or `AMZN Mktp US*2K4FJ8`. Customers see those strings in their transaction
feeds and do not recognise them, which drives support contacts and disputes.
Merchant Match turns a raw descriptor into a clean merchant name, a category,
and a location, with a confidence score.

The project exists as a portfolio piece. It must be a real, runnable system
that a reviewer can clone, start, and poke at, and it must truthfully back
this résumé line:

> Built a transaction enrichment API that turns raw card descriptors into
> clean merchant names, categories and locations, using normalization rules
> and fuzzy matching on PostgreSQL trigram (pg_trgm) indexes. Tuned queries
> with EXPLAIN ANALYZE, GIN indexes and keyset pagination; added a React and
> TypeScript dashboard for match rates; deployed on AWS Aurora (Postgres)
> with AWS CDK.

The owner is a full-stack engineer at a BNPL fintech. The code should read as
work they would ship there: pragmatic, tested, observable, not academic.

## Goals

- A Django + Django REST Framework API that enriches single and batched
  descriptors.
- A normalization layer (pure Python, table-driven rules, exhaustively unit
  tested) that strips processor prefixes, store numbers, phone numbers,
  transaction IDs and URLs, and extracts a trailing city/state.
- Tiered matching in PostgreSQL: exact alias hit on a B-tree index, then
  trigram similarity on a `pg_trgm` GIN index, then unmatched.
- A feedback endpoint that promotes a confirmed descriptor into an exact
  alias so the system improves with use.
- Every enrichment request is logged. Match-rate statistics are computed
  from that log.
- Keyset (cursor) pagination on the two large list endpoints: merchants and
  enrichment log.
- A `docs/performance.md` that records real `EXPLAIN ANALYZE` output before
  and after each index or query change, on a seeded dataset large enough for
  the plans to be meaningful (target: 50K merchants, 250K aliases, 500K log
  rows).
- A React + TypeScript dashboard: overview tiles and charts for match rate,
  a paginated enrichment log, a view of top unmatched descriptors (catalog
  gaps), and a "try a descriptor" form.
- An AWS CDK stack (Python) that provisions a VPC, an Aurora PostgreSQL
  Serverless v2 cluster, an ECS Fargate service running the API container
  behind an ALB, and Secrets Manager for credentials. It must pass
  `cdk synth`. It will not be deployed.
- CI on GitHub Actions: Python tests against a real Postgres service
  container, dashboard typecheck/lint/tests, `cdk synth`.
- Public repo at `github.com/ismumchow/merchantmatch`. The repo does not
  exist yet; the builder creates it with the authenticated `gh` CLI and
  pushes `main`. It is built in small logical commits, one per step of the
  commit plan, with real timestamps. The build runs in one session, so the
  dates will be genuine and close together; the history reads as
  incremental because each commit is a coherent step with a descriptive
  message, not because of its dates. Commit dates are never altered.

## Non-goals

- Actually deploying to AWS. The stack is written and synthesised only.
- Authentication beyond a simple API key. No users, no OAuth.
- Machine-learned matching. Rules plus trigram similarity only.
- Multi-country support. US merchants and US state codes only.
- Logo fetching, merchant websites, or any third-party data enrichment.
- Redis or any cache tier. Postgres is the only datastore.

## Anti-goals

- A single-commit dump. Commit history must read as an incremental build,
  one coherent step per commit.
- Claims in `docs/performance.md` that are not backed by pasted plan output
  from a real run.
- A dashboard that is a thin wrapper over one endpoint. It must show
  something a product owner would act on (the unmatched-descriptor view).
- Over-engineering that the owner could not defend in an interview. Every
  component should be explainable in two sentences.

## Constraints

- Owner's machine: macOS, Python 3.11, Node 20, Docker 24 (daemon must be
  started). No AWS CLI, no credentials. CDK CLI will be installed via npm
  for `synth` only.
- Postgres 16 in Docker locally, with `pg_trgm` enabled by migration.
- Everything runnable with `docker compose up` plus `make` targets.

## Approaches considered

### Matching strategy

1. **Pure trigram lookup.** Normalize, then one similarity query per
   request. Simplest, but repeat descriptors always pay the fuzzy cost and
   nothing improves over time.
2. **Tiered match with learned aliases. Chosen.** Exact alias on B-tree,
   then trigram on GIN, then unmatched. A feedback endpoint turns confirmed
   descriptors into exact aliases. Mirrors how production enrichment
   services behave and gives two distinct query shapes to tune.
3. **Hybrid full-text (`tsvector`) plus trigram.** More machinery than the
   résumé claims and harder to defend. Dropped.

### Repo shape

Monorepo with `api/`, `dashboard/`, `infra/`. One repo because the résumé
links to one. Separate repos were not considered seriously.

### CDK language

Python, so the backend developer uses one toolchain and one virtualenv.
TypeScript CDK is more common but adds a second language to the server side
for no benefit here.

### Serving the dashboard

Locally: Vite dev server with a proxy to Django. In the container: Vite
build output copied into the Django image and served by WhiteNoise. One
container, one ALB target. S3 + CloudFront was dropped as extra surface for
a stack that will not be deployed.

## Design

### Repository layout

```
merchantmatch/
  README.md
  Makefile
  docker-compose.yml           # postgres:16 for local dev
  .github/workflows/ci.yml
  api/
    pyproject.toml             # django, djangorestframework, psycopg[binary],
                               # django-environ, whitenoise, gunicorn,
                               # pytest, pytest-django, ruff
    Dockerfile                 # multi-stage: node builds dashboard, python runs api
    manage.py
    config/                    # settings.py, urls.py, wsgi.py
    merchants/                 # catalog: Category, Merchant, MerchantAlias
    enrichment/                # normalizer, matcher, EnrichmentRequest, views
    core/                      # API key auth, keyset pagination, health
    tests/
  dashboard/
    package.json               # vite, react, typescript, @tanstack/react-query,
                               # recharts, vitest, @testing-library/react
    src/
  infra/
    app.py
    stacks/
    cdk.json
    requirements.txt
  docs/
    performance.md
    superpowers/specs/
```

### Data model

`merchants.Category`
- `id`, `name` (unique), `slug`
- Seeded with roughly 20 consumer categories (Coffee, Groceries, Rideshare,
  Streaming, ...).

`merchants.Merchant`
- `id`, `name`, `slug` (unique), `category` FK, `city`, `state` (nullable:
  national brands have no single location), `created_at`
- Index: `(name, id)` composite for keyset pagination ordered by name.

`merchants.MerchantAlias`
- `id`, `merchant` FK, `alias` (the normalized form, uppercase, collapsed
  whitespace), `source` enum (`seed`, `learned`), `created_at`
- Unique on `alias`.
- GIN index on `alias` with `gin_trgm_ops`. Added in its own migration so
  `docs/performance.md` can show the plan before and after.
- The B-tree from the unique constraint serves the exact-match tier.

`enrichment.EnrichmentRequest`
- `id` (BigAutoField), `raw_descriptor`, `normalized_descriptor`,
  `extracted_city`, `extracted_state` (nullable), `merchant` FK (nullable),
  `method` enum (`exact`, `trigram`, `confirmed`, `unmatched`), `confidence`
  decimal (0..1), `latency_ms` integer, `api_key` FK (nullable; null for
  generated traffic), `created_at`
- `tokens_removed` JSON list, so the Try page can show what the normalizer
  stripped.
- `confirmed` counts as matched in every match-rate figure.
- Index: `(created_at DESC, id DESC)` for keyset pagination.
- Index: `(method, created_at)` for stats grouping.
- Index: `normalized_descriptor` where `method = 'unmatched'` (partial) for
  the top-unmatched query.

`core.ApiKey`
- `id`, `name`, `key_hash` (sha256 hex, unique), `prefix` (first 8 chars for
  display), `is_active`, `created_at`, `last_used_at`
- A management command `create_api_key --name` prints the plaintext once.

### Normalization pipeline (`enrichment/normalizer.py`)

Pure functions, no database. Input: raw string. Output: dataclass
`Normalized(text, city, state, tokens_removed)`.

Ordered steps, each a small function with a table of patterns:

1. Uppercase, replace non-ASCII, collapse whitespace.
2. Handle leading prefixes, which come in two classes (builder's call,
   after review):
   - **Processor prefixes** identify the payment processor, not the
     merchant: `SQ *`, `SQ*`, `TST*`, `TST *`, `PAYPAL *`, `PP*`, `CKE*`,
     `SP *`, `IC*`, `WL *`, `PY *`, `TOAST*`. These are dropped and recorded
     in `tokens_removed`, so `SQ *BLUE BOTTLE` matches Blue Bottle, not
     Square.
   - **Platform prefixes** identify the merchant of record: `AMZN MKTP US*`,
     `AMAZON.COM*`, `AMZN.COM`, `UBER *`, `LYFT *`, `DD *`, `DOORDASH*`,
     `APPLE.COM/BILL`, `GOOGLE *`, `SPOTIFY USA`, `NETFLIX.COM`. These are
     replaced with a canonical token (`AMAZON`, `UBER`, `LYFT`, `DOORDASH`,
     `APPLE`, `GOOGLE`, ...) that stays in the match text. So
     `AMZN Mktp US*2K4FJ8` becomes `AMAZON` and exact-matches; `UBER *TRIP`
     becomes `UBER TRIP` and matches the Uber alias `UBER TRIP`;
     `UBER *EATS` matches the separate Uber Eats merchant.
   - **Labelling convention:** the merchant is the entity that charged the
     card. `DD *DOORDASH CHIPOTLE` resolves to DoorDash, not Chipotle. The
     catalog and eval corpus follow this consistently. It is the convention
     card issuers actually use and it is easy to defend in an interview.
   The two prefix tables live in `enrichment/rules.py` next to their tests.
3. Strip URLs and domains (`HELP.UBER.COM`, `AMZN.COM/BILL`).
4. Strip phone numbers (10 digits with optional separators).
5. Strip store numbers (`#1234`, `STORE 0123`, `ST 123`).
6. Extract trailing location (builder's call, after review): if the last
   token is a two-letter US state code, set `state` and drop the token.
   Then, only if the preceding one to three tokens form a name present in
   `enrichment/fixtures/us_cities.txt` (roughly the 1,000 largest US cities
   plus every state capital, a static reference list bundled with the repo,
   loaded once into a frozenset at import so the normalizer stays pure),
   set `city` and drop those tokens. Unknown trailing words stay in the
   match text, so `BLUE BOTTLE COF CA` keeps `BLUE BOTTLE COF` and only
   yields `state=CA`. Without a known-city gate, merchant names would be
   swallowed as cities.
7. Strip transaction-ID-like tokens: any token containing both letters and
   digits with length ≥ 5, or purely numeric tokens of length ≥ 4.
8. Strip trailing punctuation and collapse whitespace again.

Tested table-driven: a list of `(raw, expected_text, expected_city,
expected_state)` cases covering every rule and several combinations.

### Matching (`enrichment/matcher.py`)

```
def match(normalized: Normalized) -> MatchResult
```

Tier 1, exact: `MerchantAlias.objects.filter(alias=normalized.text)`.
Confidence 1.0, method `exact`.

Tier 2, trigram: raw SQL via the ORM:

```sql
SELECT a.merchant_id, a.alias, similarity(a.alias, %s) AS score
FROM merchants_merchantalias a
WHERE a.alias %% %s
ORDER BY score DESC
LIMIT 3
```

`pg_trgm.similarity_threshold` is set per connection from a Django setting
(default 0.3) so the `%` operator can use the GIN index. The top row wins if
its score ≥ `MATCH_ACCEPT_THRESHOLD` (default 0.45). Confidence is the score,
method `trigram`. Because descriptors often contain extra tokens beyond the
merchant name, `word_similarity` is also evaluated during tuning and the
choice is recorded in `docs/performance.md` with plan output.

Tier 3: unmatched, confidence 0.

Location on the result: prefer the city/state extracted from the descriptor;
fall back to the merchant's own city/state.

Every call writes one `EnrichmentRequest` row with `latency_ms` measured
around the match tiers only (not serialization).

### API (all under `/api/v1/`, all require `X-Api-Key` except health)

- `GET /health/` – DB connectivity check. No auth.
- `POST /enrich/` – body `{ "descriptor": str, "amount"?: str }`. Returns
  `{ id, raw_descriptor, normalized_descriptor, merchant: {id, name, slug,
  category} | null, location: {city, state} | null, method, confidence,
  latency_ms }`.
- `POST /enrich/batch/` – body `{ "descriptors": [str, ...] }`, max 100.
  Returns a list in the same order. Single transaction, bulk insert of log
  rows.
- `POST /enrich/{id}/confirm/` – body `{ "merchant_id": int }`. In one
  transaction (builder's call, after review):
  1. Upsert `MerchantAlias(alias=normalized_descriptor)` to point at
     `merchant_id` with `source="learned"`. If the alias already exists for
     a different merchant, it is reassigned: a human correction beats a seed
     or an earlier learning.
  2. Update **every** `EnrichmentRequest` with the same
     `normalized_descriptor` whose method is `unmatched` (or whose merchant
     differs) to this merchant with `method="confirmed"`,
     `confidence=1.0`. This clears the descriptor from the catalog-gap view
     and moves the historical match rate, which is what a product owner
     expects to see after fixing a gap.
  Returns the number of requests updated. Idempotent.
- `GET /merchants/` – keyset paginated, ordered by `(name, id)`. Params:
  `cursor`, `limit` (default 50, max 200), `q` (trigram search on alias, used
  by the dashboard's confirm picker).
- `GET /merchants/{id}/` – merchant with aliases.
- `GET /requests/` – enrichment log, keyset paginated ordered by
  `(created_at DESC, id DESC)`. Params: `cursor`, `limit`, `method`.
- `GET /stats/overview/` – `{ total, matched, match_rate, by_method: {...},
  avg_latency_ms, p95_latency_ms }` over an optional `since` window.
- `GET /stats/daily/` – `[ { day, total, matched, match_rate } ]` for the
  last N days (default 30).
- `GET /stats/unmatched/` – top N normalized descriptors with
  `method = unmatched`, with counts. This is the catalog-gap view.

Keyset pagination lives in `core/pagination.py` as a DRF pagination class.
The cursor is urlsafe-base64 JSON of the last row's sort keys. Responses
carry `{ results, next_cursor }`. No `count`, deliberately, and the
performance doc explains why (`OFFSET` and `COUNT(*)` on 500K rows).

### Seed and synthetic data (`merchants/management/commands/`)

- `seed_catalog` – loads `merchants/fixtures/catalog.json`: around 300 real,
  well-known US merchants with category, city/state where it makes sense,
  and 2 to 6 hand-written aliases each reflecting how they actually appear
  on statements. This is the quality core.
- `generate_merchants --count 50000` – synthetic long-tail merchants built
  from word lists (e.g. `{ADJECTIVE} {NOUN} {TYPE}` such as `GOLDEN FORK
  DINER`) with plausible aliases. Deterministic with a seed. Used only to
  make the tables big enough that index choices matter.
- `generate_traffic --count 500000` – synthetic enrichment log rows: takes
  real catalog aliases, applies random descriptor noise (prefixes, store
  numbers, phone numbers, cities), runs them through the real pipeline, and
  mixes in a configurable share of junk descriptors so the match rate is
  realistic (target around 85 to 90 percent). Spreads `created_at` over the
  last 60 days so the daily chart has shape.
- `evaluate` – runs a held-out labelled corpus
  (`enrichment/fixtures/eval_descriptors.json`, about 200 cases with the
  expected merchant) through the pipeline and prints precision, recall, and
  the failures. Two numbers are reported and both go in the README
  (builder's call, after review):
  - **Seed-only:** 300 curated merchants loaded. This is what CI runs, fast,
    with a precision floor of 0.90.
  - **Full:** seed plus 50K synthetic merchants. This is the honest headline
    figure, since the long tail is where trigram false positives appear.
    Thresholds are tuned to this run. Measured locally and recorded in the
    README with the dataset size and the commit it was measured at.
  The synthetic generator rejects any generated name whose trigram
  similarity to a seed alias exceeds 0.6, so synthetic merchants never
  shadow real ones.

### Dashboard (`dashboard/`)

Vite + React 18 + TypeScript, TanStack Query for data, Recharts for charts,
React Router for four routes. Plain CSS modules, no component library. The
`dataviz` skill governs chart form and colour. Dark and light themes via
`prefers-color-scheme`.

Routes:

- `/` Overview: four stat tiles (match rate, total requests, avg latency,
  p95 latency), a 30-day match-rate line chart, a method breakdown bar.
- `/requests` Log: table of enrichment requests with raw → normalized →
  merchant, method badge, confidence, latency. Filter by method. "Load more"
  button driven by `next_cursor`.
- `/unmatched` Catalog gaps: ranked list of unmatched normalized
  descriptors with counts. Each row has a "map to merchant" action that
  opens a search box (hits `/merchants/?q=`) and posts to `/confirm/` on
  the most recent request for that descriptor.
- `/try` Try it: textarea for one or many descriptors, calls `/enrich/` or
  `/enrich/batch/`, shows results including which tokens the normalizer
  removed.

API key is entered once and stored in `localStorage`; a settings icon
clears it.

Tests: vitest + Testing Library for the cursor "load more" hook and the
try-it result rendering. `tsc --noEmit` and ESLint in CI.

### Infrastructure (`infra/`, Python CDK v2)

One stack `MerchantMatchStack`:

- VPC with two AZs, one NAT gateway (cost-conscious).
- Aurora PostgreSQL Serverless v2 cluster (engine 16), 0.5 to 2 ACU, one
  writer, credentials generated into Secrets Manager, in isolated subnets.
- ECS cluster, Fargate service (1 task, 0.5 vCPU / 1 GB) from
  `api/Dockerfile`, environment from the secret, in private subnets, behind
  an internet-facing ALB with a health check on `/api/v1/health/`.
- A one-off Fargate task definition for `migrate` and `seed_catalog`,
  documented in the README as the post-deploy step.
- Outputs: ALB DNS name, secret ARN.

CI runs `cdk synth` with a dummy account/region so template generation is
verified without credentials.

### Performance documentation (`docs/performance.md`)

Written during the build, not after, as a lab notebook. Each entry: the
query, the data volume, `EXPLAIN (ANALYZE, BUFFERS)` output pasted
verbatim, the change made, and the plan after. Planned entries:

1. Trigram match before and after the GIN index (seq scan with similarity
   filter vs bitmap index scan).
2. `similarity` vs `word_similarity` operators, and the effect of
   `similarity_threshold` on index selectivity.
3. Enrichment log listing: `OFFSET` pagination at page 1 vs page 5000,
   then keyset with the composite index.
4. Stats overview: the daily aggregate with and without the `(method,
   created_at)` index.
5. Top-unmatched query with and without the partial index.

### Testing strategy

- Normalizer: pure unit tests, table-driven, no DB.
- Matcher and API: pytest-django against real Postgres (Docker locally,
  service container in CI). Fixtures seed a small catalog.
- Pagination: a test that walks every page and asserts no gaps or
  duplicates across 1,000 rows with duplicate names.
- Evaluate command: asserted in a test to stay above a floor (e.g. 0.85
  precision) so threshold regressions fail CI.

### Commit plan

The repo is built in roughly this order, one commit per step, with the
performance doc entries landing alongside the change they measure:

1. README stub, license, gitignore, docker-compose, Makefile.
2. Django project skeleton, settings via env, health endpoint.
3. Catalog models and migrations, pg_trgm extension migration.
4. Normalizer with tests.
5. Matcher (exact tier) with tests.
6. Trigram tier, raw SQL, tests.
7. Enrich endpoints and request logging.
8. Seed catalog fixture and command.
9. Synthetic generators.
10. GIN index migration plus performance entry 1 and 2.
11. Keyset pagination, merchants and requests endpoints, performance entry 3.
12. Stats endpoints, indexes, performance entries 4 and 5.
13. API key auth.
14. Confirm endpoint and learned aliases.
15. Evaluate command and eval corpus, threshold tuning.
16. Dashboard scaffold and API client.
17. Overview page.
18. Requests page.
19. Unmatched page with confirm flow.
20. Try-it page.
21. Dockerfile and WhiteNoise serving.
22. GitHub Actions CI.
23. CDK stack and synth in CI.
24. README: architecture, quickstart, eval numbers, screenshots.

### Small calls settled after review

- `/enrich/` responses include `tokens_removed`.
- `/stats/unmatched/` rows include `latest_request_id` so the dashboard can
  post a confirm without a second lookup.
- `/merchants/?q=` returns the top 20 by trigram similarity with no cursor;
  without `q` it is keyset paginated.
- `amount` is accepted and stored on the request row but not used in
  matching. It is there so the log looks like a real transaction feed.
- Docker build context is the repo root, `-f api/Dockerfile`, so the image
  can copy `dashboard/`.

## Left to the builder

- Exact regex forms for each normalization rule, as long as the test table
  covers them.
- The contents of the curated catalog and the eval corpus.
- Component structure inside the dashboard.
- Gunicorn worker configuration in the container.
- Whether `word_similarity` or `similarity` wins. Decide from measured
  results and document.
