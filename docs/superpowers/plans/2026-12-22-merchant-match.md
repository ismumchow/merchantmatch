# Merchant Match Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Django + Postgres transaction-enrichment API with pg_trgm fuzzy matching, a React/TypeScript match-rate dashboard, a measured performance notebook, and a synth-verified CDK stack, in a public repo with one commit per task.

**Architecture:** A pure-Python normalizer turns a raw card descriptor into match text plus city/state. A two-tier matcher hits an exact alias on a B-tree, then falls back to trigram similarity on a GIN index. Every request is logged to one table that drives keyset-paginated listings and match-rate stats; a confirm endpoint promotes descriptors into learned aliases. A Vite dashboard reads the stats; a Dockerfile bundles both; CDK describes Aurora + Fargate.

**Tech Stack:** Python 3.11, Django 5.1, Django REST Framework 3.15, psycopg 3, PostgreSQL 16 (pg_trgm), pytest-django, ruff; Node 20, Vite 5, React 18, TypeScript 5, TanStack Query 5, Recharts 2, React Router 6, vitest; AWS CDK v2 (Python); Docker Compose; GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-22-merchant-match-design.md`

## Global Constraints

- Postgres 16 in Docker locally; `pg_trgm` enabled by a Django migration, never by hand.
- All API routes live under `/api/v1/` and require the `X-Api-Key` header, except `/api/v1/health/`.
- Match thresholds come from settings: `MATCH_SIMILARITY_THRESHOLD = 0.3` (index operator), `MATCH_ACCEPT_THRESHOLD = 0.45` (accept a trigram hit).
- Batch enrich accepts at most 100 descriptors. Descriptors are at most 255 characters.
- Keyset pagination only: default `limit` 50, max 200, response shape `{ "results": [...], "next_cursor": str | null }`, never a `count`.
- `confirmed` counts as matched in every match-rate figure.
- US only: two-letter state codes, city list from `enrichment/fixtures/us_cities.txt`.
- Labelling convention: the merchant is the entity that charged the card (`DD *DOORDASH CHIPOTLE` is DoorDash).
- Every `docs/performance.md` entry pastes verbatim `EXPLAIN (ANALYZE, BUFFERS)` output from a real run with the row counts stated.
- One commit per task, descriptive conventional-commit message, real timestamps, never amended dates.
- No Redis, no ML, no deploy.

## Review Focus

Inputs the spec implies but did not call out. Each has a test pinned to its owning task.

1. **Empty, whitespace-only, or over-length descriptor** on `/enrich/` → 400 with a field error, and no `EnrichmentRequest` row is written. (Task 9)
2. **Descriptor that normalizes to empty text** (e.g. `#1234 4155551234 CA`) → `unmatched`, no trigram query issued, row still logged. (Task 6 for the matcher, Task 9 for the logged row)
3. **Garbled or tampered cursor** on a list endpoint → 400, never a 500. (Task 12)
4. **Confirm against a merchant that does not exist, or a request that does not exist** → 404 and nothing changes; confirming twice returns 200 both times. (Task 15)
5. **Non-ASCII descriptor** (`CAFÉ MÜNCHEN NY`) → normalizer folds to ASCII and still extracts state. (Task 5)

---

## File structure

```
merchantmatch/
  .gitignore  LICENSE  README.md  Makefile  docker-compose.yml
  .github/workflows/ci.yml
  api/
    pyproject.toml  Dockerfile  manage.py  conftest.py
    config/__init__.py settings.py urls.py wsgi.py
    core/      models.py (ApiKey)  authentication.py  permissions.py
               pagination.py  views.py (health, spa)  management/commands/create_api_key.py
    merchants/ models.py  serializers.py  views.py  urls.py  synthetic.py
               fixtures/catalog.json
               management/commands/seed_catalog.py generate_merchants.py
               migrations/0001_initial.py 0002_trgm_extension.py 0003_alias_gin_index.py
    enrichment/ rules.py  normalizer.py  matcher.py  services.py  stats.py
                models.py  serializers.py  views.py  urls.py  apps.py
                fixtures/us_cities.txt  eval_descriptors.json
                management/commands/generate_traffic.py evaluate.py
    tests/ test_health.py test_normalizer.py test_matcher.py test_services.py
           test_auth.py test_enrich_api.py test_seed.py test_synthetic.py
           test_pagination.py test_list_api.py test_stats.py test_confirm.py
           test_evaluate.py
  dashboard/
    package.json vite.config.ts tsconfig.json index.html .eslintrc.cjs
    src/main.tsx App.tsx theme.css
    src/api/client.ts types.ts hooks.ts
    src/components/Layout.tsx ApiKeyGate.tsx StatTile.tsx MethodBadge.tsx MerchantPicker.tsx
    src/pages/Overview.tsx Requests.tsx Unmatched.tsx TryIt.tsx
    src/__tests__/hooks.test.tsx tryit.test.tsx
  infra/
    app.py cdk.json requirements.txt stacks/__init__.py stacks/merchant_match_stack.py
    tests/test_stack.py
  docs/performance.md
```

---

### Task 1: Repo scaffold, Postgres, Makefile

**Files:**
- Create: `.gitignore`, `LICENSE` (MIT, owner "Ismum Chowdhury"), `README.md`, `Makefile`, `docker-compose.yml`

**Interfaces:**
- Produces: `make up` starts Postgres 16 on `localhost:5432` with user/password/db all `merchantmatch`. `make psql` opens psql inside the container.

- [ ] **Step 1: Write `docker-compose.yml`**

Service `db`: image `postgres:16-alpine`, env `POSTGRES_USER=merchantmatch`, `POSTGRES_PASSWORD=merchantmatch`, `POSTGRES_DB=merchantmatch`, port `5432:5432`, named volume `pgdata`, healthcheck `pg_isready -U merchantmatch`.

- [ ] **Step 2: Write `Makefile`**

Targets: `up` (docker compose up -d --wait), `down`, `psql` (docker compose exec db psql -U merchantmatch), `install` (python -m venv api/.venv && api/.venv/bin/pip install -e "api[dev]"), `migrate`, `seed`, `run` (runserver 8000), `test` (pytest in api), `lint` (ruff check + ruff format --check), `dashboard` (npm --prefix dashboard run dev), `synth` (cd infra && npx --yes aws-cdk@2 synth). Python targets use `api/.venv/bin/python` and `cd api`.

- [ ] **Step 3: Write `.gitignore`** covering Python (`.venv`, `__pycache__`, `*.pyc`, `.pytest_cache`, `.ruff_cache`), Node (`node_modules`, `dist`), CDK (`cdk.out`), env files (`.env`), macOS (`.DS_Store`), and `api/staticfiles/`.

- [ ] **Step 4: Write `README.md` stub**: title, one-paragraph description from the spec intent, "Status: in progress" line, and a Quickstart listing `make up`, `make install`, `make migrate`, `make seed`, `make run`.

- [ ] **Step 5: Verify Postgres starts**

Run: `open -a Docker` (if the daemon is down), wait, then `make up && make psql -c '\q'` and `docker compose exec db psql -U merchantmatch -c "select version();"`
Expected: a `PostgreSQL 16.x` version line.

- [ ] **Step 6: Commit**

```bash
git add .gitignore LICENSE README.md Makefile docker-compose.yml docs/
git commit -m "chore: scaffold repo with Postgres compose, Makefile, and design docs"
```

---

### Task 2: Django project skeleton and health endpoint

**Files:**
- Create: `api/pyproject.toml`, `api/manage.py`, `api/config/{__init__,settings,urls,wsgi}.py`, `api/core/{__init__,apps,views,urls}.py`, `api/conftest.py`, `api/tests/__init__.py`, `api/tests/test_health.py`

**Interfaces:**
- Produces: `config.settings` reading `DATABASE_URL` (default `postgres://merchantmatch:merchantmatch@localhost:5432/merchantmatch`), `MATCH_SIMILARITY_THRESHOLD`, `MATCH_ACCEPT_THRESHOLD` via django-environ. `GET /api/v1/health/` → `200 {"status": "ok", "database": "ok"}`. pytest fixture `api_client` (DRF `APIClient`).

- [ ] **Step 1: Write `api/pyproject.toml`**

`[project]` name `merchantmatch-api`, `requires-python = ">=3.11"`, dependencies: `django>=5.1,<5.2`, `djangorestframework>=3.15,<3.16`, `psycopg[binary]>=3.2,<4`, `django-environ>=0.11`, `whitenoise>=6.7`, `gunicorn>=23`. Optional `dev`: `pytest>=8`, `pytest-django>=4.9`, `ruff>=0.7`. `[tool.pytest.ini_options]`: `DJANGO_SETTINGS_MODULE = "config.settings"`, `python_files = ["test_*.py"]`, `testpaths = ["tests"]`. `[tool.ruff]`: `line-length = 100`, `target-version = "py311"`, select `E, F, I, UP, B`. Use setuptools backend with `packages = find` limited to `config`, `core`, `merchants`, `enrichment`.

- [ ] **Step 2: Write the failing test**

```python
# api/tests/test_health.py
import pytest

@pytest.mark.django_db
def test_health_reports_ok(api_client):
    resp = api_client.get("/api/v1/health/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}
```

`api/conftest.py`:

```python
import pytest
from rest_framework.test import APIClient

@pytest.fixture
def api_client():
    return APIClient()
```

- [ ] **Step 3: Install and run the test to verify it fails**

Run: `make install && cd api && .venv/bin/pytest tests/test_health.py -v`
Expected: FAIL (no settings module / 404).

- [ ] **Step 4: Create the Django project**

`config/settings.py`: `env = environ.Env()`; `SECRET_KEY = env("SECRET_KEY", default="dev-insecure")`; `DEBUG = env.bool("DEBUG", default=True)`; `ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["*"])`; `INSTALLED_APPS` = django.contrib.{contenttypes,auth,postgres}, `rest_framework`, `core`, `merchants`, `enrichment` (the last two are added in their tasks; add `core` now); `DATABASES = {"default": env.db("DATABASE_URL", default=...)}`; `DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"`; `MATCH_SIMILARITY_THRESHOLD = env.float(..., default=0.3)`; `MATCH_ACCEPT_THRESHOLD = env.float(..., default=0.45)`; `REST_FRAMEWORK = {"DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"], "UNAUTHENTICATED_USER": None}`; `USE_TZ = True`, `TIME_ZONE = "UTC"`. Middleware: security, common only (no sessions, no CSRF, no auth middleware: this is a pure API).

`config/urls.py`: `path("api/v1/", include("core.urls"))`.

`core/views.py`: `class HealthView(APIView)` with `authentication_classes = []`, `permission_classes = []`; runs `SELECT 1` via `connection.cursor()`, returns 200 or 503 `{"status": "degraded", "database": "error"}`.

`core/urls.py`: `path("health/", HealthView.as_view(), name="health")`.

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd api && .venv/bin/pytest -v && .venv/bin/ruff check . && .venv/bin/ruff format --check .`
Expected: 1 passed, ruff clean.

- [ ] **Step 6: Commit**

```bash
git add api/
git commit -m "feat(api): Django project skeleton with env settings and health endpoint"
```

---

### Task 3: Catalog models, pg_trgm extension, GIN index migrations

**Files:**
- Create: `api/merchants/{__init__,apps,models,admin}.py`, `api/merchants/migrations/0001_initial.py`, `0002_trgm_extension.py`, `0003_alias_gin_index.py`
- Modify: `api/config/settings.py` (add `merchants` to `INSTALLED_APPS`)
- Test: `api/tests/test_models.py`

**Interfaces:**
- Produces: `merchants.models.Category(name unique, slug unique)`, `Merchant(name, slug unique, category FK PROTECT, city blank, state blank max 2, created_at)`, `MerchantAlias(merchant FK CASCADE related_name="aliases", alias unique max 200, source TextChoices SEED="seed"/LEARNED="learned", created_at)`. Index names: `merchant_name_id_idx` on `(name, id)`, `alias_trgm_gin_idx` GIN `gin_trgm_ops` on `alias`.

- [ ] **Step 1: Write the failing test**

```python
# api/tests/test_models.py
import pytest
from django.db import connection
from merchants.models import Category, Merchant, MerchantAlias

@pytest.mark.django_db
def test_alias_is_unique_and_cascades():
    cat = Category.objects.create(name="Coffee", slug="coffee")
    m = Merchant.objects.create(name="Blue Bottle Coffee", slug="blue-bottle-coffee", category=cat)
    MerchantAlias.objects.create(merchant=m, alias="BLUE BOTTLE COFFEE")
    with pytest.raises(Exception):
        MerchantAlias.objects.create(merchant=m, alias="BLUE BOTTLE COFFEE")

@pytest.mark.django_db
def test_trgm_extension_and_gin_index_exist():
    with connection.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
        assert cur.fetchone() == (1,)
        cur.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'alias_trgm_gin_idx'")
        indexdef = cur.fetchone()[0]
    assert "gin" in indexdef.lower() and "gin_trgm_ops" in indexdef
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd api && .venv/bin/pytest tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: merchants`.

- [ ] **Step 3: Implement models and migrations**

Models per Interfaces. `0002_trgm_extension.py` contains only `TrigramExtension()` from `django.contrib.postgres.operations`. `0003_alias_gin_index.py` adds `GinIndex(fields=["alias"], name="alias_trgm_gin_idx", opclasses=["gin_trgm_ops"])` via `AddIndex`; also declare the index in `MerchantAlias.Meta.indexes` so `makemigrations --check` stays clean. Register the three models in `admin.py` (no admin site is wired; it keeps `makemigrations` happy and costs nothing).

- [ ] **Step 4: Run tests and migration check**

Run: `cd api && .venv/bin/python manage.py makemigrations --check --dry-run && .venv/bin/pytest -v`
Expected: "No changes detected", 3 passed.

- [ ] **Step 5: Commit**

```bash
git add api/
git commit -m "feat(merchants): catalog models with pg_trgm extension and GIN alias index"
```

---

### Task 4: Enrichment request model and API key model

**Files:**
- Create: `api/enrichment/{__init__,apps,models}.py`, `api/enrichment/migrations/0001_initial.py`, `api/core/models.py`, `api/core/migrations/0001_initial.py`, `api/core/management/commands/create_api_key.py`
- Modify: `api/config/settings.py` (add `enrichment`)
- Test: `api/tests/test_models.py` (append)

**Interfaces:**
- Produces: `enrichment.models.EnrichmentRequest` with fields exactly as the spec's data model, `Method` TextChoices `EXACT="exact"`, `TRIGRAM="trigram"`, `CONFIRMED="confirmed"`, `UNMATCHED="unmatched"`; `created_at = DateTimeField(default=timezone.now)` (not auto_now_add, so generators can backdate); `tokens_removed = JSONField(default=list)`; `amount = DecimalField(12, 2, null=True)`; `confidence = DecimalField(max_digits=4, decimal_places=3)`. Indexes: `req_created_id_desc_idx` on `(-created_at, -id)`, `req_method_created_idx` on `(method, created_at)`, partial `req_unmatched_norm_idx` on `normalized_descriptor` where `method='unmatched'`.
- Produces: `core.models.ApiKey(name, key_hash unique sha256 hex, prefix 8 chars, is_active, created_at, last_used_at null)` with classmethod `ApiKey.generate(name: str) -> tuple[ApiKey, str]` returning the saved key and the plaintext (`secrets.token_urlsafe(32)`), and staticmethod `ApiKey.hash(plaintext: str) -> str`.
- Produces: `python manage.py create_api_key --name NAME` prints the plaintext once.

- [ ] **Step 1: Write the failing tests** (append to `test_models.py`)

```python
@pytest.mark.django_db
def test_api_key_generate_round_trips():
    key, plaintext = ApiKey.generate("dashboard")
    assert key.prefix == plaintext[:8]
    assert ApiKey.objects.get(key_hash=ApiKey.hash(plaintext)) == key

@pytest.mark.django_db
def test_enrichment_request_partial_index_exists():
    with connection.cursor() as cur:
        cur.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'req_unmatched_norm_idx'")
        assert "WHERE" in cur.fetchone()[0]
```

- [ ] **Step 2: Run to verify failure**

Run: `cd api && .venv/bin/pytest tests/test_models.py -v`
Expected: FAIL (import errors).

- [ ] **Step 3: Implement both models, the management command, and migrations**

Partial index: `Index(fields=["normalized_descriptor"], name="req_unmatched_norm_idx", condition=Q(method="unmatched"))`. Descending composite: `Index(F("created_at").desc(), F("id").desc(), name="req_created_id_desc_idx")`.

- [ ] **Step 4: Verify**

Run: `cd api && .venv/bin/python manage.py makemigrations --check --dry-run && .venv/bin/pytest -v && .venv/bin/ruff check .`
Expected: no changes, 5 passed.

- [ ] **Step 5: Commit**

```bash
git add api/
git commit -m "feat: enrichment request log and API key models"
```

---

### Task 5: Normalizer

**Files:**
- Create: `api/enrichment/rules.py`, `api/enrichment/normalizer.py`, `api/enrichment/fixtures/us_cities.txt`
- Test: `api/tests/test_normalizer.py`

**Interfaces:**
- Produces: `enrichment.normalizer.Normalized` frozen dataclass `(text: str, city: str | None, state: str | None, tokens_removed: tuple[str, ...])` and `normalize(raw: str) -> Normalized`.
- Produces in `rules.py`: `PROCESSOR_PREFIXES: list[re.Pattern]`, `PLATFORM_PREFIXES: list[tuple[re.Pattern, str]]`, `US_STATES: frozenset[str]`, `load_cities() -> frozenset[str]` (uppercased lines of `us_cities.txt`, cached with `functools.lru_cache`).

- [ ] **Step 1: Write `us_cities.txt`**

One city per line, uppercase, roughly the 1,000 largest US cities by population plus every state capital. Multi-word cities keep their spaces (`SAN FRANCISCO`, `NEW YORK`). No state suffix. Builder generates this from their own knowledge; it is reference data, exactness is not critical, but it must include every city used in the test table and catalog.

- [ ] **Step 2: Write the failing table-driven test**

```python
# api/tests/test_normalizer.py
import pytest
from enrichment.normalizer import normalize

CASES = [
    # raw, text, city, state
    ("SQ *BLUE BOTTLE COF 4155551234 CA", "BLUE BOTTLE COF", None, "CA"),
    ("SQ *BLUE BOTTLE COF SAN FRANCISCO CA", "BLUE BOTTLE COF", "SAN FRANCISCO", "CA"),
    ("AMZN Mktp US*2K4FJ8", "AMAZON", None, None),
    ("AMAZON.COM*1A2B3C4D5 AMZN.COM/BILL WA", "AMAZON", None, "WA"),
    ("UBER *TRIP HELP.UBER.COM", "UBER TRIP", None, None),
    ("UBER *EATS", "UBER EATS", None, None),
    ("DD *DOORDASH CHIPOTLE 855-431-0459 CA", "DOORDASH CHIPOTLE", None, "CA"),
    ("TST* JOES PIZZA #123 NEW YORK NY", "JOES PIZZA", "NEW YORK", "NY"),
    ("PAYPAL *SPOTIFY 4029357733", "SPOTIFY", None, None),
    ("APPLE.COM/BILL 866-712-7753 CA", "APPLE", None, "CA"),
    ("NETFLIX.COM", "NETFLIX", None, None),
    ("7-ELEVEN 32784 BROOKLYN NY", "7-ELEVEN", "BROOKLYN", "NY"),
    ("MOTEL 6 #1234 AUSTIN TX", "MOTEL 6", "AUSTIN", "TX"),
    ("TRADER JOE'S #552 QPS BROOKLYN NY", "TRADER JOE'S QPS", "BROOKLYN", "NY"),
    ("WHOLEFDS MKT 10258 NEW YORK NY", "WHOLEFDS MKT", "NEW YORK", "NY"),
    ("CAFÉ MÜNCHEN NY", "CAFE MUNCHEN", None, "NY"),
    ("#1234 4155551234 CA", "", None, "CA"),
    ("   ", "", None, None),
    ("MCDONALD'S F12345 CHICAGO IL", "MCDONALD'S", "CHICAGO", "IL"),
    ("GOOGLE *YouTubePremium g.co/helppay#", "GOOGLE YOUTUBEPREMIUM", None, None),
]

@pytest.mark.parametrize("raw,text,city,state", CASES)
def test_normalize(raw, text, city, state):
    n = normalize(raw)
    assert (n.text, n.city, n.state) == (text, city, state)

def test_tokens_removed_records_what_was_stripped():
    n = normalize("SQ *BLUE BOTTLE COF 4155551234 CA")
    assert "SQ *" in n.tokens_removed and "4155551234" in n.tokens_removed and "CA" in n.tokens_removed
```

- [ ] **Step 3: Run to verify failure**

Run: `cd api && .venv/bin/pytest tests/test_normalizer.py -v`
Expected: FAIL with ImportError.

- [ ] **Step 4: Implement `rules.py` and `normalizer.py`**

`normalize` applies, in order: ASCII fold (`unicodedata.normalize("NFKD")`, drop combining marks), uppercase, collapse whitespace; platform prefixes (regex anchored at start, replaced by canonical token, original recorded); processor prefixes (anchored at start, removed, original recorded); URL/domain tokens (token contains `.COM`, `.CO/`, `.NET`, `.ORG`, `HTTP`, `WWW.`, or `G.CO/`); phone numbers (`\(?\d{3}\)?[-. ]?\d{3}[-. ]?\d{4}` and 11-digit with leading 1); store numbers (`#\d+`, `STORE \d+`, `ST \d+`); trailing state then known-city (state only if last token in `US_STATES`; then try 3-, 2-, 1-token suffix against `load_cities()`); transaction IDs (token with ≥2 digits and ≥1 letter and len ≥5, or purely numeric len ≥4); trailing `*` or `-` punctuation; collapse whitespace. Each removed fragment is appended to `tokens_removed` in order.

Platform table (pattern → canonical): `AMZN MKTP US\*?` → `AMAZON`; `AMAZON\.COM\*?` → `AMAZON`; `AMZN\.COM(/BILL)?` → `AMAZON`; `UBER \*` → `UBER `; `LYFT \*` → `LYFT `; `DD \*DOORDASH` → `DOORDASH`; `DD \*` → `DOORDASH `; `DOORDASH\*` → `DOORDASH `; `APPLE\.COM/BILL` → `APPLE`; `GOOGLE \*` → `GOOGLE `; `NETFLIX\.COM` → `NETFLIX`. Processor table: `SQ \*`, `SQ\*`, `TST\* ?`, `PAYPAL \*`, `PP\*`, `CKE\*`, `SP \*`, `IC\*`, `WL \*`, `PY \*`, `TOAST\*`.

- [ ] **Step 5: Run to verify pass**

Run: `cd api && .venv/bin/pytest tests/test_normalizer.py -v`
Expected: 21 passed. Adjust the city list, not the test table, if a city is missing.

- [ ] **Step 6: Commit**

```bash
git add api/enrichment api/tests/test_normalizer.py
git commit -m "feat(enrichment): rule-based descriptor normalizer with city/state extraction"
```

---

### Task 6: Matcher, exact tier

**Files:**
- Create: `api/enrichment/matcher.py`
- Test: `api/tests/test_matcher.py`, `api/conftest.py` (add `catalog` fixture)

**Interfaces:**
- Produces: `enrichment.matcher.MatchResult` frozen dataclass `(merchant: Merchant | None, method: str, confidence: float, matched_alias: str | None)` and `match(text: str) -> MatchResult`. Empty `text` returns `MatchResult(None, "unmatched", 0.0, None)` without touching the DB.
- Produces: pytest fixture `catalog` that creates categories Coffee, Rideshare, Streaming, Groceries and merchants Blue Bottle Coffee (`BLUE BOTTLE COFFEE`, `BLUE BOTTLE COF`), Uber (`UBER TRIP`, `UBER`), Uber Eats (`UBER EATS`), Spotify (`SPOTIFY`, `SPOTIFY USA`), Trader Joe's (`TRADER JOES`, `TRADER JOE'S`) and returns a dict slug → Merchant.

- [ ] **Step 1: Write the failing tests**

```python
# api/tests/test_matcher.py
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
```

- [ ] **Step 2: Run to verify failure** — `cd api && .venv/bin/pytest tests/test_matcher.py -v` → ImportError.

- [ ] **Step 3: Implement `match` with only the exact tier** (`MerchantAlias.objects.select_related("merchant").filter(alias=text).first()`), falling through to unmatched.

- [ ] **Step 4: Run to verify pass** — 2 passed.

- [ ] **Step 5: Commit**

```bash
git add api/enrichment/matcher.py api/tests api/conftest.py
git commit -m "feat(enrichment): matcher with exact alias tier"
```

---

### Task 7: Matcher, trigram tier

**Files:**
- Modify: `api/enrichment/matcher.py`, `api/enrichment/apps.py`
- Test: `api/tests/test_matcher.py` (append)

**Interfaces:**
- Produces: trigram fallback using `MerchantAlias.objects.filter(alias__trigram_similar=text).annotate(score=TrigramSimilarity("alias", text)).order_by("-score")[:3]`; accept top row when `score >= settings.MATCH_ACCEPT_THRESHOLD`; `confidence = round(score, 3)`, `method = "trigram"`.
- Produces: `enrichment.apps.EnrichmentConfig.ready()` connects `django.db.backends.signals.connection_created` to a handler that executes `SELECT set_limit(%s)` with `settings.MATCH_SIMILARITY_THRESHOLD` so the `%` operator uses the GIN index with the configured threshold on every connection.

- [ ] **Step 1: Write the failing tests** (append)

```python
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
```

- [ ] **Step 2: Run to verify failure** — the first two fail (unmatched); the third fails because the value is still the Postgres default 0.3.

- [ ] **Step 3: Implement the trigram tier and the signal handler.**

- [ ] **Step 4: Run to verify pass** — `cd api && .venv/bin/pytest tests/test_matcher.py -v` → 5 passed.

- [ ] **Step 5: Commit**

```bash
git add api/enrichment
git add api/tests/test_matcher.py
git commit -m "feat(enrichment): trigram similarity tier with per-connection threshold"
```

---

### Task 8: API key authentication

**Files:**
- Create: `api/core/authentication.py`, `api/core/permissions.py`
- Modify: `api/config/settings.py` (`REST_FRAMEWORK` defaults), `api/conftest.py` (add `api_key` fixture returning `(ApiKey, plaintext)` and `auth_client` fixture: `APIClient` with `HTTP_X_API_KEY` credentials)
- Test: `api/tests/test_auth.py`

**Interfaces:**
- Produces: `ApiKeyAuthentication(BaseAuthentication)`: reads `X-Api-Key`; missing header → `None` (unauthenticated); unknown or inactive key → `AuthenticationFailed`; valid → returns `(None, api_key)` and updates `last_used_at` at most once per 60 s. `HasApiKey(BasePermission)`: `request.auth is not None`. Settings: `DEFAULT_AUTHENTICATION_CLASSES = ["core.authentication.ApiKeyAuthentication"]`, `DEFAULT_PERMISSION_CLASSES = ["core.permissions.HasApiKey"]`.

- [ ] **Step 1: Write the failing tests**

```python
# api/tests/test_auth.py
import pytest
from rest_framework.test import APIClient

@pytest.mark.django_db
def test_health_needs_no_key():
    assert APIClient().get("/api/v1/health/").status_code == 200

@pytest.mark.django_db
def test_missing_key_is_401(api_key):
    assert APIClient().get("/api/v1/whoami/").status_code in (401, 403)

@pytest.mark.django_db
def test_bad_key_is_401():
    c = APIClient(); c.credentials(HTTP_X_API_KEY="nope")
    assert c.get("/api/v1/whoami/").status_code == 401

@pytest.mark.django_db
def test_inactive_key_is_401(api_key):
    key, plaintext = api_key
    key.is_active = False; key.save()
    c = APIClient(); c.credentials(HTTP_X_API_KEY=plaintext)
    assert c.get("/api/v1/whoami/").status_code == 401
```

`GET /api/v1/whoami/` is a protected view in `core/views.py` returning `{"key": prefix, "name": name}`; the dashboard uses it to validate a stored key.

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement authentication, permission, `WhoAmIView` (`core/urls.py`: `path("whoami/", ...)`), settings, fixtures.**
- [ ] **Step 4: Run full suite** — `cd api && .venv/bin/pytest -v` → all pass.
- [ ] **Step 5: Commit**

```bash
git add api/
git commit -m "feat(core): API key authentication with hashed keys"
```

---

### Task 9: Enrich service and endpoints

**Files:**
- Create: `api/enrichment/services.py`, `api/enrichment/serializers.py`, `api/enrichment/views.py`, `api/enrichment/urls.py`
- Modify: `api/config/urls.py`
- Test: `api/tests/test_services.py`, `api/tests/test_enrich_api.py`

**Interfaces:**
- Produces: `services.enrich(raw: str, *, amount: Decimal | None = None, api_key: ApiKey | None = None, created_at: datetime | None = None) -> EnrichmentRequest` (normalize, match, time the two with `time.perf_counter`, save row). `services.enrich_batch(raws: list[str], *, api_key=None) -> list[EnrichmentRequest]` (same order, `bulk_create` in one transaction).
- Produces: `EnrichmentRequestSerializer` output: `id, raw_descriptor, normalized_descriptor, tokens_removed, merchant: {id, name, slug, category} | null, location: {city, state} | null, matched_alias?` (not stored; omit), `method, confidence (float), latency_ms, created_at`. Location: extracted city/state if either present, else merchant's city/state if merchant has a state, else null.
- Produces: `POST /api/v1/enrich/` body `{descriptor: str (1..255, stripped non-empty), amount?: decimal}` → 201; `POST /api/v1/enrich/batch/` body `{descriptors: [str] (1..100 items, each 1..255)}` → 201 list.

- [ ] **Step 1: Write failing service tests**

```python
# api/tests/test_services.py
@pytest.mark.django_db
def test_enrich_logs_request_with_location(catalog):
    req = enrich("SQ *BLUE BOTTLE COF SAN FRANCISCO CA")
    assert req.merchant == catalog["blue-bottle-coffee"]
    assert (req.method, req.extracted_city, req.extracted_state) == ("exact", "SAN FRANCISCO", "CA")
    assert req.latency_ms >= 0 and "SQ *" in req.tokens_removed

@pytest.mark.django_db
def test_enrich_batch_preserves_order_and_duplicates(catalog):
    reqs = enrich_batch(["UBER *TRIP", "ZZZZ QQQQ", "UBER *TRIP"])
    assert [r.method for r in reqs] == ["exact", "unmatched", "exact"]
    assert EnrichmentRequest.objects.count() == 3
```

- [ ] **Step 2: Write failing API tests**

```python
# api/tests/test_enrich_api.py
@pytest.mark.django_db
def test_enrich_endpoint(auth_client, catalog):
    resp = auth_client.post("/api/v1/enrich/", {"descriptor": "SQ *BLUE BOTTLE COF SAN FRANCISCO CA"}, format="json")
    assert resp.status_code == 201
    body = resp.json()
    assert body["merchant"]["slug"] == "blue-bottle-coffee"
    assert body["location"] == {"city": "SAN FRANCISCO", "state": "CA"}
    assert body["method"] == "exact" and body["confidence"] == 1.0

@pytest.mark.django_db
@pytest.mark.parametrize("payload", [{"descriptor": ""}, {"descriptor": "   "}, {"descriptor": "X" * 256}, {}])
def test_enrich_rejects_bad_descriptor_without_logging(auth_client, catalog, payload):
    resp = auth_client.post("/api/v1/enrich/", payload, format="json")
    assert resp.status_code == 400 and "descriptor" in resp.json()
    assert EnrichmentRequest.objects.count() == 0

@pytest.mark.django_db
def test_batch_limit(auth_client, catalog):
    resp = auth_client.post("/api/v1/enrich/batch/", {"descriptors": ["X"] * 101}, format="json")
    assert resp.status_code == 400

@pytest.mark.django_db
def test_batch_ok(auth_client, catalog):
    resp = auth_client.post("/api/v1/enrich/batch/", {"descriptors": ["UBER *TRIP", "nope nope"]}, format="json")
    assert resp.status_code == 201 and [r["method"] for r in resp.json()] == ["exact", "unmatched"]
```

- [ ] **Step 3: Run to verify failure.** — ImportErrors / 404s.
- [ ] **Step 4: Implement services, serializers (`EnrichInputSerializer`, `BatchEnrichInputSerializer` with `ListField(child=CharField(min_length=1, max_length=255), min_length=1, max_length=100)`), `EnrichView`, `BatchEnrichView`, urls (`path("api/v1/", include("enrichment.urls"))`).**
- [ ] **Step 5: Run full suite and ruff** — all pass.
- [ ] **Step 6: Commit**

```bash
git add api/
git commit -m "feat(enrichment): enrich and batch endpoints with request logging"
```

---

### Task 10: Curated catalog and seed command

**Files:**
- Create: `api/merchants/fixtures/catalog.json`, `api/merchants/management/commands/seed_catalog.py`
- Test: `api/tests/test_seed.py`

**Interfaces:**
- Produces: `catalog.json` as `{"categories": [{"name", "slug"}], "merchants": [{"name", "slug", "category": slug, "city": str|"" , "state": str|"", "aliases": [str]}]}` with at least 300 merchants and at least 2 aliases each. Aliases are already-normalized text (what `normalize()` would output). Categories (20): Coffee, Restaurants, Fast Food, Groceries, Rideshare, Food Delivery, Streaming, Software & Cloud, Retail, Online Marketplace, Pharmacy, Gas & Auto, Travel & Airlines, Hotels, Fitness, Telecom, Utilities, Entertainment, Home Improvement, Clothing.
- Produces: `python manage.py seed_catalog` idempotent upsert by slug / alias; prints counts.

- [ ] **Step 1: Write the failing test**

```python
# api/tests/test_seed.py
@pytest.mark.django_db
def test_seed_catalog_is_idempotent_and_normalized():
    call_command("seed_catalog", verbosity=0)
    n_m, n_a = Merchant.objects.count(), MerchantAlias.objects.count()
    assert n_m >= 300 and n_a >= 2 * n_m
    call_command("seed_catalog", verbosity=0)
    assert (Merchant.objects.count(), MerchantAlias.objects.count()) == (n_m, n_a)
    for alias in MerchantAlias.objects.values_list("alias", flat=True):
        assert normalize(alias).text == alias, alias
```

The last assertion is the important one: an alias that the normalizer would rewrite can never be hit by the exact tier.

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Write `catalog.json`.** Real, recognisable US merchants spread across the 20 categories: national chains (Starbucks, Chipotle, Target, Costco, CVS, Shell, Delta, Marriott, Planet Fitness, Verizon, Con Edison, AMC, Home Depot, Old Navy...), platforms (Amazon, Uber, Uber Eats, Lyft, DoorDash, Grubhub, Instacart, Netflix, Spotify, Apple, Google, Microsoft, Adobe, Dropbox...), and a few dozen well-known regional ones. Aliases reflect statement forms after normalization (`STARBUCKS`, `STARBUCKS STORE`, `WHOLEFDS MKT`, `WHOLE FOODS`, `TRADER JOES`, `TRADER JOE'S`, `CHICK-FIL-A`, `CHICKFILA`). National brands: empty city/state. Local ones: city/state set.
- [ ] **Step 4: Implement `seed_catalog`** using `update_or_create` for categories and merchants, `get_or_create` for aliases with `source="seed"`, inside `transaction.atomic()`.
- [ ] **Step 5: Run to verify pass** and run `make seed` against the dev DB.
- [ ] **Step 6: Commit**

```bash
git add api/merchants
git add api/tests/test_seed.py
git commit -m "feat(merchants): curated catalog of 300+ US merchants and seed command"
```

---

### Task 11: Synthetic merchants and traffic generators

**Files:**
- Create: `api/merchants/synthetic.py`, `api/merchants/management/commands/generate_merchants.py`, `api/enrichment/management/commands/generate_traffic.py`
- Test: `api/tests/test_synthetic.py`

**Interfaces:**
- Produces: `synthetic.merchant_names(count: int, seed: int) -> Iterator[tuple[str, str]]` yielding `(name, category_slug)` from word lists (`{ADJ} {NOUN} {TYPE}`, e.g. `GOLDEN FORK DINER`); `synthetic.aliases_for(name: str, rng: random.Random) -> list[str]` (the name, name + `INC`/`LLC`, first-word + initials, a vowel-dropped form); `synthetic.noisy_descriptor(alias: str, rng: random.Random, cities: list[tuple[str,str]]) -> str` (random *processor* prefix only, never a platform prefix, optional store number, phone, trailing known-city/state, random casing; every addition must be something `normalize()` strips, so the alias round-trips); `synthetic.junk_descriptor(rng) -> str`.
- Produces: `generate_merchants --count 50000 --seed 42`: generates names, rejects any with `similarity(alias, seed_alias) > 0.6` against existing seed aliases (batch check with `unnest` and a temporary `set_limit(0.6)`), bulk-inserts merchants + aliases in chunks of 2,000 with `source="seed"` and slug `syn-<n>`.
- Produces: `generate_traffic --count 100000 --days 60 --junk-rate 0.12 --seed 42`: builds descriptors from a random sample of seed-catalog aliases (not synthetic), runs the real `normalize` + `match`, assigns `created_at` uniformly over the last `days`, `bulk_create` in chunks of 5,000. Prints the resulting match rate.

- [ ] **Step 1: Write the failing tests**

```python
# api/tests/test_synthetic.py
def test_names_are_deterministic():
    assert list(merchant_names(5, 1)) == list(merchant_names(5, 1))

def test_noisy_descriptor_normalizes_back(catalog):
    rng = random.Random(0)
    for _ in range(50):
        d = noisy_descriptor("BLUE BOTTLE COF", rng, [("BROOKLYN", "NY")])
        assert normalize(d).text == "BLUE BOTTLE COF", d

@pytest.mark.django_db
def test_generate_merchants_skips_lookalikes(catalog):
    call_command("generate_merchants", count=200, seed=1, verbosity=0)
    assert Merchant.objects.filter(slug__startswith="syn-").count() >= 150
    lookalikes = (MerchantAlias.objects.filter(merchant__slug__startswith="syn-")
                  .annotate(s=TrigramSimilarity("alias", "BLUE BOTTLE COFFEE")).filter(s__gt=0.6))
    assert not lookalikes.exists(), list(lookalikes.values_list("alias", "s"))

@pytest.mark.django_db
def test_generate_traffic_spreads_dates(catalog):
    call_command("generate_traffic", count=300, days=10, junk_rate=0.2, seed=1, verbosity=0)
    qs = EnrichmentRequest.objects.all()
    assert qs.count() == 300
    assert (qs.latest("created_at").created_at - qs.earliest("created_at").created_at).days >= 7
    assert qs.filter(method="unmatched").count() >= 30
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run tests, then load the dev DB:**

Run: `cd api && .venv/bin/python manage.py generate_merchants --count 50000 && .venv/bin/python manage.py generate_traffic --count 500000`
Expected: ~50K `syn-` merchants, ~250K aliases total, 500K requests, printed match rate between 0.80 and 0.92. (The traffic run takes 10 to 25 minutes; run it in the background and continue.)

- [ ] **Step 5: Commit**

```bash
git add api/
git commit -m "feat: synthetic merchant and traffic generators for load-realistic data"
```

---

### Task 12: Keyset pagination and list endpoints

**Files:**
- Create: `api/core/pagination.py`, `api/merchants/serializers.py`, `api/merchants/views.py`, `api/merchants/urls.py`
- Modify: `api/enrichment/views.py`, `api/enrichment/urls.py`, `api/config/urls.py`
- Test: `api/tests/test_pagination.py`, `api/tests/test_list_api.py`

**Interfaces:**
- Produces: `core.pagination.KeysetPagination(BasePagination)` with class attrs `ordering: tuple[str, ...]` (all ascending or all `-`descending, last element the unique `id`), `default_limit = 50`, `max_limit = 200`, `cursor_param = "cursor"`, `limit_param = "limit"`. Methods: `paginate_queryset(queryset, request, view=None) -> list`, `get_paginated_response(data) -> Response({"results": data, "next_cursor": str | None})`, `encode_cursor(values: list) -> str` (urlsafe b64 JSON, datetimes as ISO strings), `decode_cursor(token: str) -> list` raising `rest_framework.exceptions.ValidationError({"cursor": "invalid cursor"})` on any failure. Applies the row-value predicate `(col1, col2) > (%s, %s)` (or `<` for descending) via `queryset.extra(where=[...], params=[...])`, orders by `ordering`, fetches `limit + 1` to know whether a next page exists. Subclasses `MerchantPagination(ordering=("name","id"))`, `RequestPagination(ordering=("-created_at","-id"))`.
- Produces: `GET /api/v1/merchants/` (`q` → uppercase it, filter aliases with `alias__trigram_similar=q` so the GIN index is used, annotate `TrigramSimilarity`, take the best alias per merchant, return the top 20 merchants by score with `next_cursor: null`; without `q` → keyset), `GET /api/v1/merchants/{id}/` with `aliases: [str]`, `GET /api/v1/requests/` with optional `method` filter.

- [ ] **Step 1: Write the failing pagination test**

```python
# api/tests/test_pagination.py
@pytest.mark.django_db
def test_walks_all_rows_without_gaps_or_dupes(auth_client, catalog):
    cat = Category.objects.get(slug="coffee")
    Merchant.objects.bulk_create([Merchant(name=f"Dup {i % 7}", slug=f"dup-{i}", category=cat) for i in range(1000)])
    seen, cursor = [], None
    while True:
        url = "/api/v1/merchants/?limit=200" + (f"&cursor={cursor}" if cursor else "")
        body = auth_client.get(url).json()
        seen += [m["id"] for m in body["results"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == Merchant.objects.count() and len(set(seen)) == len(seen)

@pytest.mark.django_db
def test_bad_cursor_is_400(auth_client, catalog):
    assert auth_client.get("/api/v1/merchants/?cursor=not-base64!!").status_code == 400
    assert auth_client.get("/api/v1/merchants/?cursor=" + base64.urlsafe_b64encode(b'"x"').decode()).status_code == 400

@pytest.mark.django_db
def test_limit_is_capped(auth_client, catalog):
    resp = auth_client.get("/api/v1/merchants/?limit=999")
    assert resp.status_code == 200 and len(resp.json()["results"]) <= 200
```

- [ ] **Step 2: Write the failing list API tests**

```python
# api/tests/test_list_api.py
@pytest.mark.django_db
def test_merchant_search(auth_client, catalog):
    body = auth_client.get("/api/v1/merchants/?q=blue botle").json()
    assert body["results"][0]["slug"] == "blue-bottle-coffee" and body["next_cursor"] is None

@pytest.mark.django_db
def test_merchant_detail_has_aliases(auth_client, catalog):
    m = catalog["uber"]
    assert set(auth_client.get(f"/api/v1/merchants/{m.id}/").json()["aliases"]) == {"UBER TRIP", "UBER"}

@pytest.mark.django_db
def test_requests_newest_first_and_filter(auth_client, catalog):
    enrich_batch(["UBER *TRIP", "nope nope", "SPOTIFY"])
    body = auth_client.get("/api/v1/requests/").json()
    assert [r["raw_descriptor"] for r in body["results"]] == ["SPOTIFY", "nope nope", "UBER *TRIP"]
    body = auth_client.get("/api/v1/requests/?method=unmatched").json()
    assert [r["raw_descriptor"] for r in body["results"]] == ["nope nope"]
```

- [ ] **Step 3: Run to verify failure.**
- [ ] **Step 4: Implement pagination, serializers (`MerchantSerializer`, `MerchantDetailSerializer`), views (`MerchantListView(ListAPIView)`, `MerchantDetailView(RetrieveAPIView)`, `RequestListView(ListAPIView)` with `select_related("merchant__category")`), urls.**
- [ ] **Step 5: Run full suite** — all pass.
- [ ] **Step 6: Commit**

```bash
git add api/
git commit -m "feat: keyset pagination with merchant and request list endpoints"
```

---

### Task 13: Stats endpoints

**Files:**
- Create: `api/enrichment/stats.py`
- Modify: `api/enrichment/views.py`, `api/enrichment/urls.py`, `api/enrichment/serializers.py`
- Test: `api/tests/test_stats.py`

**Interfaces:**
- Produces in `stats.py` (raw SQL via `connection.cursor()`, so the exact statements can be pasted into the performance doc):
  - `overview(since: datetime | None) -> dict`: `{total, matched, match_rate (float, 4 dp, 0.0 when total 0), by_method: {exact, trigram, confirmed, unmatched}, avg_latency_ms (float), p95_latency_ms (float via percentile_cont(0.95))}`. `matched = exact + trigram + confirmed`.
  - `daily(days: int = 30) -> list[dict]`: `[{day: "YYYY-MM-DD", total, matched, match_rate}]` ascending, one row per day that has data, `date_trunc('day', created_at)`.
  - `top_unmatched(limit: int = 50) -> list[dict]`: `[{normalized_descriptor, count, latest_request_id, sample_raw}]` where `latest_request_id = max(id)` and `sample_raw` is the raw descriptor of that latest request.
- Produces: `GET /api/v1/stats/overview/?since=ISO`, `GET /api/v1/stats/daily/?days=30`, `GET /api/v1/stats/unmatched/?limit=50`.

- [ ] **Step 1: Write the failing tests**

```python
# api/tests/test_stats.py
@pytest.mark.django_db
def test_overview_counts_confirmed_as_matched(auth_client, catalog):
    enrich_batch(["UBER *TRIP", "BLUE BOTTL COFFEE", "nope nope", "zzzz qqqq"])
    EnrichmentRequest.objects.filter(raw_descriptor="zzzz qqqq").update(method="confirmed", merchant=catalog["uber"], confidence=1)
    body = auth_client.get("/api/v1/stats/overview/").json()
    assert body["total"] == 4 and body["matched"] == 3 and body["match_rate"] == 0.75
    assert body["by_method"] == {"exact": 1, "trigram": 1, "confirmed": 1, "unmatched": 1}
    assert body["p95_latency_ms"] >= body["avg_latency_ms"] >= 0

@pytest.mark.django_db
def test_overview_empty(auth_client):
    assert auth_client.get("/api/v1/stats/overview/").json()["match_rate"] == 0.0

@pytest.mark.django_db
def test_daily_and_unmatched(auth_client, catalog):
    enrich("nope nope"); enrich("nope nope"); enrich("other junk")
    daily = auth_client.get("/api/v1/stats/daily/?days=7").json()
    assert len(daily) == 1 and daily[0]["total"] == 3
    top = auth_client.get("/api/v1/stats/unmatched/?limit=10").json()
    assert top[0]["normalized_descriptor"] == "NOPE NOPE" and top[0]["count"] == 2
    assert top[0]["latest_request_id"] == EnrichmentRequest.objects.filter(raw_descriptor="nope nope").latest("id").id
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run full suite** — all pass.
- [ ] **Step 5: Commit**

```bash
git add api/
git commit -m "feat(enrichment): match-rate overview, daily series, and catalog-gap stats"
```

---

### Task 14: Performance notebook, entries 1 to 5

**Files:**
- Create: `docs/performance.md`
- Possibly modify: `api/enrichment/matcher.py` (if `word_similarity` wins), `api/config/settings.py` (threshold defaults)

**Interfaces:**
- Consumes: the dev DB loaded in Task 11 (50K synthetic + 300 seed merchants, 500K requests). State the actual counts (`SELECT count(*)`) at the top of the doc.

- [ ] **Step 1: Entry 1, trigram before/after GIN.** Run `cd api && .venv/bin/python manage.py migrate merchants 0002` to drop the GIN index. In `make psql`: `SELECT set_limit(0.3); EXPLAIN (ANALYZE, BUFFERS) SELECT merchant_id, alias, similarity(alias, 'BLUE BOTTL COFFEE') AS score FROM merchants_merchantalias WHERE alias % 'BLUE BOTTL COFFEE' ORDER BY score DESC LIMIT 3;` Paste. Then `migrate merchants 0003` and paste again. Record both execution times in a two-row table.
- [ ] **Step 2: Entry 2, `similarity` vs `word_similarity`.** Run the `evaluate` command? Not yet built. Instead: for 10 noisy descriptors from the catalog (list them in the doc), show the top-3 scores under `similarity` and under `word_similarity(alias, text)` / `<%` operator, with EXPLAIN for each operator. Decide which the matcher uses. If `word_similarity` wins, switch `matcher.py` to `TrigramWordSimilarity` and the `trigram_word_similar` lookup, re-run Task 7's tests, and record the reason. Also show `set_limit(0.2)` vs `0.3` vs `0.4` on the GIN bitmap's `Rows Removed by Index Recheck`.
- [ ] **Step 3: Entry 3, OFFSET vs keyset.** `EXPLAIN (ANALYZE, BUFFERS) SELECT ... FROM enrichment_enrichmentrequest ORDER BY created_at DESC, id DESC LIMIT 50 OFFSET 250000;` versus the keyset form with `(created_at, id) < (%s, %s)` using a real `(created_at, id)` pair from row ~250,000. Paste both. Note buffers read.
- [ ] **Step 4: Entry 4, stats daily with/without `req_method_created_idx`.** `DROP INDEX` inside a transaction with `BEGIN; DROP INDEX req_method_created_idx; EXPLAIN ...; ROLLBACK;` so nothing is lost. Paste both.
- [ ] **Step 5: Entry 5, top-unmatched with/without the partial index.** Same `BEGIN/ROLLBACK` technique.
- [ ] **Step 6: Write a short "What I'd do next" section** (e.g. `pg_stat_statements`, covering index for the request list, partitioning the log by month) in three bullets.
- [ ] **Step 7: Run full suite** (in case the matcher changed) and commit

```bash
git add docs/performance.md api/
git commit -m "docs: performance notebook with EXPLAIN ANALYZE for trigram, keyset, and stats queries"
```

---

### Task 15: Confirm endpoint and learned aliases

**Files:**
- Modify: `api/enrichment/services.py`, `views.py`, `urls.py`, `serializers.py`
- Test: `api/tests/test_confirm.py`

**Interfaces:**
- Produces: `services.confirm(request_id: int, merchant_id: int) -> int` (rows updated). Raises `EnrichmentRequest.DoesNotExist` / `Merchant.DoesNotExist` (views map to 404). In one `transaction.atomic()`: `MerchantAlias.objects.update_or_create(alias=normalized, defaults={"merchant": m, "source": "learned"})`; then `EnrichmentRequest.objects.filter(normalized_descriptor=normalized).exclude(merchant=m, method="confirmed").update(merchant=m, method="confirmed", confidence=1)`. If `normalized` is empty, raise `ValidationError({"detail": "descriptor normalizes to empty text"})` → 400.
- Produces: `POST /api/v1/enrich/{id}/confirm/` body `{merchant_id}` → `200 {"updated": int, "alias": str}`.

- [ ] **Step 1: Write the failing tests**

```python
# api/tests/test_confirm.py
@pytest.mark.django_db
def test_confirm_learns_alias_and_backfills(auth_client, catalog):
    reqs = enrich_batch(["BLU BTTL", "BLU BTTL", "BLU BTTL"])
    assert all(r.method == "unmatched" for r in reqs)
    m = catalog["blue-bottle-coffee"]
    resp = auth_client.post(f"/api/v1/enrich/{reqs[-1].id}/confirm/", {"merchant_id": m.id}, format="json")
    assert resp.status_code == 200 and resp.json()["updated"] == 3
    assert EnrichmentRequest.objects.filter(method="confirmed", merchant=m).count() == 3
    assert MerchantAlias.objects.get(alias="BLU BTTL").source == "learned"
    assert enrich("BLU BTTL").method == "exact"
    assert auth_client.post(f"/api/v1/enrich/{reqs[-1].id}/confirm/", {"merchant_id": m.id}, format="json").json()["updated"] == 0

@pytest.mark.django_db
def test_confirm_reassigns_wrong_alias(auth_client, catalog):
    req = enrich("UBER EATS")
    resp = auth_client.post(f"/api/v1/enrich/{req.id}/confirm/", {"merchant_id": catalog["uber"].id}, format="json")
    assert resp.status_code == 200
    assert MerchantAlias.objects.get(alias="UBER EATS").merchant == catalog["uber"]

@pytest.mark.django_db
def test_confirm_404s(auth_client, catalog):
    req = enrich("nope nope")
    assert auth_client.post(f"/api/v1/enrich/{req.id}/confirm/", {"merchant_id": 999999}, format="json").status_code == 404
    assert auth_client.post("/api/v1/enrich/999999/confirm/", {"merchant_id": catalog["uber"].id}, format="json").status_code == 404
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run full suite** — all pass.
- [ ] **Step 5: Commit**

```bash
git add api/
git commit -m "feat(enrichment): confirm endpoint that learns aliases and backfills requests"
```

---

### Task 16: Evaluation corpus and command

**Files:**
- Create: `api/enrichment/fixtures/eval_descriptors.json`, `api/enrichment/management/commands/evaluate.py`
- Modify: `README.md` (eval numbers section, filled at the end of this task)
- Test: `api/tests/test_evaluate.py`

**Interfaces:**
- Produces: `eval_descriptors.json` as `[{"descriptor": str, "expected": slug | null}]`, at least 200 cases, written independently of `catalog.json` aliases: realistic statement lines for catalog merchants with noise (prefixes, store numbers, phones, cities, misspellings and truncations like `STARBUCKS STORE 08` or `CHIPOTLE 1839`), plus at least 25 with `expected: null` (bank fees, ATM withdrawals, unknown local businesses).
- Produces: `evaluate --json` printing `{"total", "matched", "correct", "precision", "recall", "failures": [{descriptor, expected, got, method, confidence}]}`; human output lists failures. `precision = correct / matched`, `recall = correct / cases_with_expected`. Runs through `normalize` + `match` only (no log rows).

- [ ] **Step 1: Write the failing test**

```python
# api/tests/test_evaluate.py
@pytest.mark.django_db
def test_seed_only_precision_floor():
    call_command("seed_catalog", verbosity=0)
    out = io.StringIO()
    call_command("evaluate", json=True, stdout=out)
    report = json.loads(out.getvalue())
    assert report["total"] >= 200
    assert report["precision"] >= 0.90, report["failures"]
    assert report["recall"] >= 0.80, report["failures"]
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Write the corpus and the command.**
- [ ] **Step 4: Run the test; iterate on normalizer rules and catalog aliases (never on the corpus) until the floors pass.** Then run `evaluate` against the full dev DB (seed + 50K synthetic) and record both results in `README.md` under "Match quality" with dataset sizes and the short commit SHA. If the full-DB precision is below 0.85, raise `MATCH_ACCEPT_THRESHOLD` and re-measure; record the final value and why.
- [ ] **Step 5: Commit**

```bash
git add api/ README.md
git commit -m "feat(enrichment): labelled eval corpus, evaluate command, and measured match quality"
```

---

### Task 17: Dashboard scaffold, API client, key gate

**Files:**
- Create: `dashboard/` via `npm create vite@latest dashboard -- --template react-ts`, then `src/api/client.ts`, `src/api/types.ts`, `src/components/ApiKeyGate.tsx`, `src/components/Layout.tsx`, `src/theme.css`, `vite.config.ts` (proxy `/api` → `http://localhost:8000`), vitest config with `jsdom`.
- Test: `dashboard/src/__tests__/client.test.ts`

**Interfaces:**
- Produces: `client.ts`: `getApiKey(): string | null`, `setApiKey(k: string | null)` (localStorage key `mm.apiKey`, try/catch), `apiFetch<T>(path: string, init?: RequestInit): Promise<T>` (prefixes `/api/v1`, adds `X-Api-Key`, throws `ApiError {status, body}` on non-2xx). `types.ts` mirrors the API shapes: `EnrichmentRequest`, `Merchant`, `Overview`, `DailyPoint`, `UnmatchedRow`, `Page<T> = {results: T[]; next_cursor: string | null}`.
- Produces: `ApiKeyGate` renders children when `/whoami/` succeeds with the stored key, else a single-field form; `Layout` has a top nav with the four routes and a "key" button that clears the key.
- Deps: `react-router-dom@6`, `@tanstack/react-query@5`, `recharts@2`; dev: `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/jest-dom`, `@testing-library/user-event`, `eslint` (template default).

- [ ] **Step 1: Scaffold** with the Vite template and install deps. Delete template boilerplate.
- [ ] **Step 2: Write the failing test**

```ts
// src/__tests__/client.test.ts
it("sends the key header and unwraps JSON", async () => {
  setApiKey("abc");
  const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200 }));
  await expect(apiFetch("/health/")).resolves.toEqual({ ok: 1 });
  expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/health/");
  expect(new Headers(fetchMock.mock.calls[0][1]?.headers).get("X-Api-Key")).toBe("abc");
});
it("throws ApiError with status on failure", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 401 }));
  await expect(apiFetch("/whoami/")).rejects.toMatchObject({ status: 401 });
});
```

- [ ] **Step 3: Run to verify failure** — `npm --prefix dashboard test -- --run`.
- [ ] **Step 4: Implement client, types, gate, layout, theme tokens** (CSS variables on `:root`, dark via `prefers-color-scheme`), router in `App.tsx` with four placeholder pages, `QueryClientProvider` in `main.tsx`.
- [ ] **Step 5: Verify** — `npm --prefix dashboard test -- --run && npm --prefix dashboard run build && npx --prefix dashboard tsc --noEmit -p dashboard`. Start API and dashboard, open `http://localhost:5173`, enter a key from `create_api_key`, see the nav.
- [ ] **Step 6: Commit**

```bash
git add dashboard/
git commit -m "feat(dashboard): Vite React scaffold with API client and key gate"
```

---

### Task 18: Overview page

**Files:**
- Create: `dashboard/src/api/hooks.ts` (start), `src/components/StatTile.tsx`, `src/pages/Overview.tsx`
- Test: none beyond typecheck (charts are visually verified)

**Interfaces:**
- Produces hooks: `useOverview()`, `useDaily(days = 30)` via `useQuery`.
- Produces: `StatTile({label, value, hint?})`. Overview shows four tiles (match rate as percent with 1 dp, total requests with thousands separators, avg latency ms, p95 latency ms), a 30-day line chart of `match_rate` (y domain 0 to 1, formatted as percent) and a horizontal bar of `by_method`. Load the `dataviz` skill before writing the charts; use its palette tokens and axis/tooltip rules.

- [ ] **Step 1: Implement hooks, tile, page.**
- [ ] **Step 2: Verify** against the loaded dev DB: tiles populated, line has 60 points' worth of days capped to 30, bars ordered exact, trigram, confirmed, unmatched. `tsc --noEmit` clean, `npm run lint` clean.
- [ ] **Step 3: Commit**

```bash
git add dashboard/
git commit -m "feat(dashboard): overview page with match-rate tiles and trend chart"
```

---

### Task 19: Requests page with cursor "load more"

**Files:**
- Create: `src/pages/Requests.tsx`, `src/components/MethodBadge.tsx`
- Modify: `src/api/hooks.ts` (`useRequests(method?: string)` with `useInfiniteQuery`, `getNextPageParam: last => last.next_cursor ?? undefined`)
- Test: `src/__tests__/hooks.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
it("useRequests accumulates pages by cursor", async () => {
  const pages = [
    { results: [{ id: 2 }, { id: 1 }], next_cursor: "c1" },
    { results: [{ id: 0 }], next_cursor: null },
  ];
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((url) =>
    Promise.resolve(new Response(JSON.stringify(String(url).includes("cursor=c1") ? pages[1] : pages[0]))));
  const { result } = renderHook(() => useRequests(), { wrapper });
  await waitFor(() => expect(result.current.data?.pages).toHaveLength(1));
  await act(() => result.current.fetchNextPage());
  await waitFor(() => expect(result.current.data?.pages.flatMap(p => p.results).map(r => r.id)).toEqual([2, 1, 0]));
  expect(result.current.hasNextPage).toBe(false);
  expect(fetchMock).toHaveBeenCalledTimes(2);
});
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement.** Table columns: time, raw → normalized, merchant (or em-dash), method badge, confidence (2 dp), latency. Method filter as a segmented control (All, exact, trigram, confirmed, unmatched). "Load more" button disabled while fetching, hidden when no next page.
- [ ] **Step 4: Verify** test passes, page scrolls through the 500K-row dev DB without a count query (check the Django console).
- [ ] **Step 5: Commit**

```bash
git add dashboard/
git commit -m "feat(dashboard): request log with method filter and cursor-based load more"
```

---

### Task 20: Unmatched page with confirm flow

**Files:**
- Create: `src/pages/Unmatched.tsx`, `src/components/MerchantPicker.tsx`
- Modify: `src/api/hooks.ts` (`useUnmatched(limit = 50)`, `useMerchantSearch(q)` with 250 ms debounce and `enabled: q.length >= 2`, `useConfirm()` mutation invalidating `unmatched`, `overview`, `daily`, `requests`)

- [ ] **Step 1: Implement.** Each row: normalized descriptor, sample raw, count, "Map to merchant" button → inline `MerchantPicker` (text input, results list from `/merchants/?q=`, click → `POST /enrich/{latest_request_id}/confirm/`). On success show "Updated N requests" and the row disappears on refetch.
- [ ] **Step 2: Verify** end to end on the dev DB: confirm one gap, watch the overview match rate move.
- [ ] **Step 3: Commit**

```bash
git add dashboard/
git commit -m "feat(dashboard): catalog-gap view with map-to-merchant confirm flow"
```

---

### Task 21: Try-it page

**Files:**
- Create: `src/pages/TryIt.tsx`
- Modify: `src/api/hooks.ts` (`useEnrich()` mutation: one line → `/enrich/`, many → `/enrich/batch/`)
- Test: `src/__tests__/tryit.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
it("renders merchant, method and removed tokens for a result", () => {
  render(<ResultCard result={{ id: 1, raw_descriptor: "SQ *BLUE BOTTLE COF CA", normalized_descriptor: "BLUE BOTTLE COF",
    tokens_removed: ["SQ *", "CA"], merchant: { id: 1, name: "Blue Bottle Coffee", slug: "blue-bottle-coffee", category: "Coffee" },
    location: { city: null, state: "CA" }, method: "exact", confidence: 1, latency_ms: 3, created_at: "2026-01-01T00:00:00Z" }} />);
  expect(screen.getByText("Blue Bottle Coffee")).toBeInTheDocument();
  expect(screen.getByText("exact")).toBeInTheDocument();
  expect(screen.getByText("SQ *")).toBeInTheDocument();
});
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** `ResultCard` (exported from `TryIt.tsx`) and the page: textarea, "Enrich" button, one card per line, removed tokens shown as struck-through chips.
- [ ] **Step 4: Verify** tests, lint, typecheck.
- [ ] **Step 5: Commit**

```bash
git add dashboard/
git commit -m "feat(dashboard): try-it page showing normalization and match results"
```

---

### Task 22: Production container serving API and dashboard

**Files:**
- Create: `api/Dockerfile`, `.dockerignore`
- Modify: `api/config/settings.py` (WhiteNoise middleware, `STATIC_ROOT`, `WHITENOISE_ROOT = BASE_DIR / "dashboard_dist"`, `WHITENOISE_INDEX_FILE = True`), `api/core/views.py` (`SpaView` serving `dashboard_dist/index.html` for any non-`/api/` path when the file exists), `api/config/urls.py` (catch-all last)

**Interfaces:**
- Produces: multi-stage image: stage 1 `node:20-alpine` runs `npm ci && npm run build` in `dashboard/`; stage 2 `python:3.11-slim` installs `api/`, copies `dashboard/dist` to `/app/dashboard_dist`, runs `collectstatic`, `CMD gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --access-logfile -`. Build context is repo root: `docker build -f api/Dockerfile -t merchantmatch .`

- [ ] **Step 1: Write Dockerfile, settings, SPA view.**
- [ ] **Step 2: Verify**

Run: `docker build -f api/Dockerfile -t merchantmatch . && docker run --rm -p 8000:8000 -e DATABASE_URL=postgres://merchantmatch:merchantmatch@host.docker.internal:5432/merchantmatch merchantmatch`
Expected: `curl localhost:8000/api/v1/health/` → ok; `curl -s localhost:8000/requests | head -3` → the SPA HTML.

- [ ] **Step 3: Run API test suite** (SPA view must not break 404s for unknown `/api/` paths: add `test_unknown_api_path_is_404` to `test_health.py`).
- [ ] **Step 4: Commit**

```bash
git add api/ .dockerignore
git commit -m "build: multi-stage image serving the API and dashboard with gunicorn and WhiteNoise"
```

---

### Task 23: GitHub Actions CI

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Produces three jobs on push and pull_request: `api` (services: `postgres:16` with the same user/password/db, `pip install -e "api[dev]"`, `ruff check`, `ruff format --check`, `makemigrations --check`, `pytest`), `dashboard` (`npm ci`, `npm run lint`, `tsc --noEmit`, `vitest --run`, `npm run build`), `infra` (added in Task 24; create the job now running `echo pending` so the file lands with the others, then replace).

- [ ] **Step 1: Write the workflow.** `DATABASE_URL=postgres://merchantmatch:merchantmatch@localhost:5432/merchantmatch` for the api job.
- [ ] **Step 2: Create the GitHub repo and push**

Run: `gh repo create ismumchow/merchantmatch --public --source=. --remote=origin --description "Transaction enrichment API: raw card descriptors to clean merchants with Postgres pg_trgm" --push`

- [ ] **Step 3: Verify** — `gh run watch` until api and dashboard jobs are green. Fix anything that differs from local (usually the Postgres host or Node cache path) and commit the fix.
- [ ] **Step 4: Commit** (if not already included)

```bash
git add .github/
git commit -m "ci: run API tests against Postgres and dashboard checks on every push"
git push
```

---

### Task 24: CDK stack

**Files:**
- Create: `infra/app.py`, `infra/cdk.json`, `infra/requirements.txt` (`aws-cdk-lib>=2.170,<3`, `constructs>=10`, `pytest`), `infra/stacks/__init__.py`, `infra/stacks/merchant_match_stack.py`, `infra/tests/test_stack.py`, `infra/README.md`
- Modify: `.github/workflows/ci.yml` (infra job), `Makefile` (`synth` already present)

**Interfaces:**
- Produces: `MerchantMatchStack(Stack)` with: `ec2.Vpc(max_azs=2, nat_gateways=1)` with public, private-with-egress, and private-isolated subnet groups; `rds.DatabaseCluster(engine=AuroraPostgresEngineVersion.VER_16_4, writer=ClusterInstance.serverless_v2("writer"), serverless_v2_min_capacity=0.5, serverless_v2_max_capacity=2, credentials=Credentials.from_generated_secret("merchantmatch"), default_database_name="merchantmatch", vpc_subnets isolated, storage_encrypted=True, removal_policy=DESTROY)`; `ecs.Cluster`; `ecs_patterns.ApplicationLoadBalancedFargateService(cpu=512, memory_limit_mib=1024, desired_count=1, task_image_options=TaskImageOptions(image=ContainerImage.from_asset(repo_root, file="api/Dockerfile"), container_port=8000, environment={"DEBUG": "false", "ALLOWED_HOSTS": "*"}, secrets={"DATABASE_URL": ...}), public_load_balancer=True)` with health check path `/api/v1/health/`; since the secret stores fields not a URL, add `DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD` as `ecs.Secret.from_secrets_manager(cluster.secret, field)` and make `config/settings.py` assemble `DATABASE_URL` from those when `DATABASE_URL` is unset; `cluster.connections.allow_default_port_from(service.service)`; a second `FargateTaskDefinition` "migrate" with the same image, command `["python", "manage.py", "migrate"]`, documented in `infra/README.md` as `aws ecs run-task`; `CfnOutput` for ALB DNS and secret ARN.

- [ ] **Step 1: Write the failing assertion test**

```python
# infra/tests/test_stack.py
def test_stack_has_aurora_serverless_and_fargate():
    app = App(); stack = MerchantMatchStack(app, "Test", env=Environment(account="123456789012", region="us-east-1"))
    t = Template.from_stack(stack)
    t.resource_count_is("AWS::RDS::DBCluster", 1)
    t.has_resource_properties("AWS::RDS::DBCluster", {"Engine": "aurora-postgresql", "ServerlessV2ScalingConfiguration": {"MinCapacity": 0.5, "MaxCapacity": 2}})
    t.resource_count_is("AWS::ECS::Service", 1)
    t.has_resource_properties("AWS::ElasticLoadBalancingV2::TargetGroup", {"HealthCheckPath": "/api/v1/health/"})
    t.resource_count_is("AWS::ECS::TaskDefinition", 2)
```

- [ ] **Step 2: Run to verify failure** — `cd infra && python -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/pytest -v`.
- [ ] **Step 3: Implement the stack, `app.py`, `cdk.json` (`"app": ".venv/bin/python app.py"` locally; CI overrides with `--app "python app.py"`).** Add the `DB_*` assembly to `config/settings.py` with a unit test in `api/tests/test_settings.py` that imports a helper `core.db_url.build(host, port, name, user, password) -> str`.
- [ ] **Step 4: Verify** — `cd infra && .venv/bin/pytest -v && CDK_DEFAULT_ACCOUNT=123456789012 CDK_DEFAULT_REGION=us-east-1 npx --yes aws-cdk@2 synth --app ".venv/bin/python app.py" --quiet` exits 0 and `cdk.out/MerchantMatchStack.template.json` exists.
- [ ] **Step 5: Replace the CI `infra` job**: set up Python and Node, install requirements, run pytest, run `synth` with the dummy env. Push and watch it go green.
- [ ] **Step 6: Commit**

```bash
git add infra/ api/ .github/ 
git commit -m "infra: CDK stack for Aurora Serverless v2 and Fargate, verified by synth in CI"
git push
```

---

### Task 25: README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Write the final README**: one-paragraph pitch; an ASCII architecture diagram (client → ALB → Fargate (Django) → Aurora; dashboard served from the same container); "How matching works" (normalizer steps with one example traced through, then the two tiers, with the confirm loop); Quickstart (compose, install, migrate, seed, create key, run, dashboard); API table (every endpoint, one line each, with a curl example for `/enrich/`); "Match quality" (the two measured numbers from Task 16); "Performance" (three headline before/after figures linking to `docs/performance.md`); "Infrastructure" (what the CDK stack provisions and that it is synth-verified, not deployed); "Development" (make targets, CI); screenshots of the four dashboard pages saved under `docs/screenshots/` taken from the loaded dev DB.
- [ ] **Step 2: Verify** every command in the Quickstart on a fresh clone in `/tmp`: `make up && make install && make migrate && make seed && cd api && .venv/bin/python manage.py create_api_key --name local`.
- [ ] **Step 3: Commit and push**

```bash
git add README.md docs/screenshots/
git commit -m "docs: README with architecture, quickstart, API reference, and measured results"
git push
```

- [ ] **Step 4: Confirm `https://github.com/ismumchow/merchantmatch` renders the README and CI is green** with `gh run list --limit 3`.
