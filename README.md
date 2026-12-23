# Merchant Match

Transaction enrichment API. Card networks hand banks and fintechs raw
descriptor strings like `SQ *BLUE BOTTLE COF 4155551234 CA` or
`AMZN Mktp US*2K4FJ8`. Customers don't recognise them, which drives support
contacts and disputes. Merchant Match turns a raw descriptor into a clean
merchant name, a category and a location, with a confidence score, using
rule-based normalization and PostgreSQL trigram (`pg_trgm`) fuzzy matching.

**Status:** in progress.

## Quickstart

```bash
make up        # Postgres 16 in Docker
make install   # Python venv + deps
make migrate
make seed      # curated merchant catalog
make run       # API on http://localhost:8000
```
