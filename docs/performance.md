# Performance notebook

Lab notes from tuning the two hot paths (the fuzzy alias lookup and the request-log reads)
on a dataset large enough for the planner's choices to matter. Every plan below is pasted
verbatim from `EXPLAIN (ANALYZE, BUFFERS)` on the local Postgres 16 container
(`postgres:16-alpine`, Apple Silicon, default `shared_buffers`), after `ANALYZE`.

**Dataset at the time of measurement**

| table | rows |
|---|---:|
| `merchants_merchant` | 50,317 (422 curated + 49,895 synthetic long-tail) |
| `merchants_merchantalias` | 159,595 |
| `enrichment_enrichmentrequest` | 500,000 (generated traffic, 12% junk, spread over 60 days) |

Reproduce: `make up && make install && make migrate && make seed`, then
`python manage.py generate_merchants --count 50000` and
`python manage.py generate_traffic --count 500000`. The SQL below runs in `make psql`.

---

## 1. Fuzzy alias lookup: sequential scan vs. GIN trigram index

The trigram tier runs `alias % :text` and ranks by `similarity()`. Without an index, `%`
has to compute trigram similarity for every alias row.

**Before** (`python manage.py migrate merchants 0002`, which drops `alias_trgm_gin_idx`):

```sql
SELECT set_limit(0.3);
EXPLAIN (ANALYZE, BUFFERS)
SELECT merchant_id, alias, similarity(alias, 'BLUE BOTTL COFFEE') AS score
FROM merchants_merchantalias
WHERE alias % 'BLUE BOTTL COFFEE'
ORDER BY score DESC, id
LIMIT 5;
```

```
 Limit  (cost=3636.24..3636.26 rows=5 width=39) (actual time=508.575..508.577 rows=5 loops=1)
   Buffers: shared hit=1647
   ->  Sort  (cost=3636.24..3636.28 rows=16 width=39) (actual time=508.574..508.575 rows=5 loops=1)
         Sort Key: (similarity((alias)::text, 'BLUE BOTTL COFFEE'::text)) DESC, id
         Sort Method: quicksort  Memory: 25kB
         Buffers: shared hit=1647
         ->  Seq Scan on merchants_merchantalias  (cost=0.00..3635.98 rows=16 width=39) (actual time=0.050..508.523 rows=9 loops=1)
               Filter: ((alias)::text % 'BLUE BOTTL COFFEE'::text)
               Rows Removed by Filter: 159586
               Buffers: shared hit=1641
 Planning Time: 1.263 ms
 Execution Time: 508.610 ms
```

**After** (`python manage.py migrate`, re-creating the index):

```
 Limit  (cost=228.16..228.17 rows=5 width=39) (actual time=4.947..4.948 rows=5 loops=1)
   Buffers: shared hit=461
   ->  Sort  (cost=228.16..228.20 rows=16 width=39) (actual time=4.946..4.947 rows=5 loops=1)
         Sort Key: (similarity((alias)::text, 'BLUE BOTTL COFFEE'::text)) DESC, id
         Sort Method: quicksort  Memory: 25kB
         Buffers: shared hit=461
         ->  Bitmap Heap Scan on merchants_merchantalias  (cost=168.40..227.90 rows=16 width=39) (actual time=2.256..4.915 rows=9 loops=1)
               Recheck Cond: ((alias)::text % 'BLUE BOTTL COFFEE'::text)
               Rows Removed by Index Recheck: 697
               Heap Blocks: exact=382
               Buffers: shared hit=458
               ->  Bitmap Index Scan on alias_trgm_gin_idx  (cost=0.00..168.39 rows=16 width=0) (actual time=2.210..2.210 rows=706 loops=1)
                     Index Cond: ((alias)::text % 'BLUE BOTTL COFFEE'::text)
                     Buffers: shared hit=76
 Planning Time: 0.707 ms
 Execution Time: 5.060 ms
```

| | rows scanned | buffers | time |
|---|---:|---:|---:|
| seq scan + filter | 159,595 | 1,641 | 508.6 ms |
| GIN bitmap scan | 706 candidates, 9 survive recheck | 458 | 5.1 ms |

**100x.** The GIN index is lossy (706 candidates share enough trigrams; 697 are thrown out
by the recheck), which is why the heap scan still touches 382 blocks. That is the
expected shape for `gin_trgm_ops`: cheap to find candidates, exact check on the heap.

Note for anyone repeating this: `enrichment.0001` originally depended on
`merchants.0003_alias_gin_index` (what `makemigrations` pins by default), so unapplying
0003 cascaded into dropping the request log. The dependency now points at
`merchants.0001`, which is all the foreign key needs.

---

## 2. `similarity` vs `word_similarity`, and where the threshold goes

Descriptors carry extra tokens (`DOORDASH CHIPOTLE`, `SHOPRITE OF BROOKLYN`), so plain
`similarity()` penalises short aliases that are *contained* in the text.
`word_similarity()` measures the best-matching word run instead. Top-3 candidates per
query, both scores side by side:

```
            q            |       alias        | sim  | word_sim
-------------------------+--------------------+------+----------
 AMERICAN AIR            | AMERICAN AIR       | 1.00 |     1.00
 AMERICAN AIR            | AMERICAN AIRLINES  | 0.61 |     0.65
 AMERICAN AIR            | AMERICAN EAGLE     | 0.50 |     0.60
 BLUE BOTTL COFFEE       | BLUE BOTTLE COFFEE | 0.84 |     0.84
 BLUE BOTTL COFFEE       | BLUE BOTTLE COF    | 0.60 |     0.75
 BLUE BOTTL COFFEE       | BLUE BOTTLE        | 0.47 |     0.82
 DOORDASH CHIPOTLE       | CHIPOTLE           | 0.50 |     1.00
 DOORDASH CHIPOTLE       | DOORDASH           | 0.50 |     1.00
 DOORDASH CHIPOTLE       | DD DOORDASH        | 0.45 |     0.82
 ETSY SOMESHOP           | ETSY               | 0.36 |     1.00
 HEB ONLINE              | HEB ONLINE         | 1.00 |     1.00
 HEB ONLINE              | AMC ONLINE         | 0.47 |     0.64
 SHOPRITE OF BROOKLYN    | SHOPRITE           | 0.43 |     1.00
 SHOPRITE OF BROOKLYN    | IKEA BROOKLYN      | 0.35 |     0.64
 UBER EATS PENDING       | UBER PENDING       | 0.72 |     0.72
 UBER EATS PENDING       | UBER EATS          | 0.56 |     1.00
 VERIZON WRLS MY ACCT VE | VERIZON WRLS       | 0.59 |     1.00
 VERIZON WRLS MY ACCT VE | VERIZON            | 0.36 |     1.00
 VERIZON WRLS MY ACCT VE | VERIZON WIRELESS   | 0.30 |     0.53
```

Two things fall out of this table:

1. `word_similarity` alone is not a ranking either: `DOORDASH CHIPOTLE` scores 1.00 for
   both DoorDash and Chipotle, and `UBER EATS PENDING` would still prefer `UBER PENDING`
   on raw `similarity`. What actually disambiguates is position: the merchant of record is
   the *leading* phrase. The matcher therefore keeps `similarity` for candidate retrieval
   and applies one rule on top: among index candidates, an alias that is the whole leading
   phrase of the text wins, longest first. That resolves every row above the way an
   issuer's labelling convention would (DoorDash, Uber Eats, ShopRite, Etsy, Verizon).

2. The `<%` operator (word_similarity with the default `pg_trgm.word_similarity_threshold`
   = 0.6) did **not** use the GIN index in this measurement:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT merchant_id, alias FROM merchants_merchantalias
WHERE alias <% 'SHOPRITE OF BROOKLYN'
ORDER BY word_similarity(alias, 'SHOPRITE OF BROOKLYN') DESC, id LIMIT 5;
```

```
         ->  Seq Scan on merchants_merchantalias  (cost=0.00..3635.98 rows=16 width=39) (actual time=0.754..642.663 rows=2 loops=1)
 Execution Time: 642.748 ms
```

   so switching the WHERE clause to `<%` would have thrown away the 100x from entry 1.
   Decision: retrieve with `%` (indexed), re-rank in Python. The whole fuzzy tier stays at
   a handful of milliseconds.

**Where to set `pg_trgm.similarity_threshold`.** The `%` operator's threshold decides how
many candidates the index yields. Same query (`SHOPRITE OF BROOKLYN`) at four settings:

| `set_limit` | index rows | recheck removed | survivors | time |
|---:|---:|---:|---:|---:|
| 0.2 | 5 | 2 | 3 | 2.0 ms |
| 0.3 | 3 | 1 | 2 | 1.5 ms |
| 0.4 | 2 | 1 | 1 | 0.5 ms |
| 0.5 | 0 | 0 | 0 | 0.5 ms |

At 0.5 the correct alias (`SHOPRITE`, similarity 0.43) is gone before the leading-phrase
rule can see it. 0.3 keeps it with almost no extra work, so that is the default
(`MATCH_SIMILARITY_THRESHOLD`), set per connection in `enrichment/apps.py` with
`set_config('pg_trgm.similarity_threshold', ...)`. The stricter accept bar for a
non-leading fuzzy hit (`MATCH_ACCEPT_THRESHOLD = 0.45`) is applied in Python so it can be
tuned without touching the index path.

---

## 3. Request log paging: `OFFSET` vs keyset

The request log is read newest-first by the dashboard, 50 rows at a time. The composite
index `req_created_id_desc_idx` on `(created_at DESC, id DESC)` exists either way; the
question is how the *next page* is asked for.

**`OFFSET`, page 5,001** (the way most paginators do it):

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, raw_descriptor, method, created_at
FROM enrichment_enrichmentrequest
ORDER BY created_at DESC, id DESC
LIMIT 50 OFFSET 250000;
```

```
 Limit  (cost=27194.20..27199.64 rows=50 width=48) (actual time=210.203..210.233 rows=50 loops=1)
   Buffers: shared hit=242977 read=8285 written=1943
   ->  Index Scan using req_created_id_desc_idx on enrichment_enrichmentrequest  (cost=0.42..54387.99 rows=500000 width=48) (actual time=0.041..203.516 rows=250050 loops=1)
         Buffers: shared hit=242977 read=8285 written=1943
 Planning Time: 0.784 ms
 Execution Time: 210.272 ms
```

The index is used, and it does not matter: Postgres still walks 250,050 index entries and
fetches 250,050 heap tuples to throw 250,000 of them away. 251,262 buffers for 50 rows.

**Keyset**, same page, using the sort keys of the last row the client saw
(`core/pagination.py` encodes them in `next_cursor`):

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, raw_descriptor, method, created_at
FROM enrichment_enrichmentrequest
WHERE (created_at, id) < ('2026-11-23 16:40:29.12107+00', 306129)
ORDER BY created_at DESC, id DESC
LIMIT 50;
```

```
 Limit  (cost=0.42..9.73 rows=50 width=48) (actual time=0.031..0.217 rows=50 loops=1)
   Buffers: shared hit=53
   ->  Index Scan using req_created_id_desc_idx on enrichment_enrichmentrequest  (cost=0.42..46321.25 rows=248762 width=48) (actual time=0.030..0.212 rows=50 loops=1)
         Index Cond: (ROW(created_at, id) < ROW('2026-11-23 16:40:29.12107+00'::timestamp with time zone, 306129))
         Buffers: shared hit=53
 Planning Time: 0.808 ms
 Execution Time: 0.265 ms
```

| | buffers | time |
|---|---:|---:|
| `OFFSET 250000` | 251,262 | 210.3 ms |
| keyset `(created_at, id) < (…)` | 53 | 0.27 ms |

The row-value comparison is the detail that matters: `(created_at, id) < (ts, id)` becomes
a single `Index Cond` and the scan starts exactly at the cursor. The equivalent
`created_at < ts OR (created_at = ts AND id < id)` is not recognised as a range on the
composite index. Cost is flat in page depth, which is why the API has no `page` parameter.

This is also why the list endpoints do not return a `count`:

```
EXPLAIN (ANALYZE, BUFFERS) SELECT count(*) FROM enrichment_enrichmentrequest;
 Finalize Aggregate  (actual time=19.508..20.941 rows=1 loops=1)
   ->  Parallel Index Only Scan using enrichment_enrichmentrequest_api_key_id_25f3fc1b ... (rows=166667 loops=3)
 Execution Time: 20.994 ms
```

21 ms on every page request (and growing with the table) to print a number nobody pages to.

---

## 4. Match-rate stats: the `(method, created_at)` index

The overview endpoint groups the last N days by method; the daily endpoint buckets the
last 30 days. The schema originally shipped `(method, created_at)` for these. Measured
with the index dropped inside a transaction (`BEGIN; DROP INDEX ...; EXPLAIN ...; ROLLBACK;`)
so nothing was lost:

**Overview, last 7 days, without `req_method_created_idx`:**

```
 GroupAggregate  (actual time=36.428..37.808 rows=3 loops=1)
   ->  Sort  (actual time=28.611..31.021 rows=58427 loops=1)
         ->  Bitmap Heap Scan on enrichment_enrichmentrequest  (actual time=4.417..22.449 rows=58427 loops=1)
               Recheck Cond: (created_at >= (now() - '7 days'::interval))
               Heap Blocks: exact=9265
               ->  Bitmap Index Scan on req_created_id_desc_idx  (rows=58427 loops=1)
 Execution Time: 38.132 ms
```

**With it:** identical plan, 38.5 ms. The planner never picked `(method, created_at)`: a
range on `created_at` cannot use an index whose leading column is `method`, and the
pagination index already answers the range. The index as designed was 19 MB of nothing
for this query.

What it *did* help was the daily series, as an index-only scan, because `method` is in the
index and the `FILTER (WHERE method IN (...))` can be evaluated without the heap:

```
 ->  Index Only Scan using req_method_created_idx on enrichment_enrichmentrequest  (actual time=7.529..69.143 rows=249736 loops=1)
       Index Cond: (created_at >= (now() - '30 days'::interval))
       Heap Fetches: 15088
 Execution Time: 141.635 ms
```

(`Index Cond` on a non-leading column means a full index scan with a filter, which is
still cheaper than the heap.) So the right shape is the same two columns the other way
round. Tried in a transaction, then shipped as `enrichment/0002_tune_stats_indexes`
(`req_created_method_idx` on `(created_at, method)`):

```
 ->  Index Only Scan using req_created_method_idx on enrichment_enrichmentrequest  (actual time=0.075..48.540 rows=249746 loops=1)
       Index Cond: (created_at >= (now() - '30 days'::interval))
       Heap Fetches: 0
       Buffers: shared hit=1 read=985
 Execution Time: 117.706 ms
```

| daily, 30 days | buffers | heap fetches | time |
|---|---:|---:|---:|
| `(method, created_at)` | 17,521 | 15,088 | 141.6 ms |
| `(created_at, method)` | 989 | 0 | 117.7 ms |

The remaining 117 ms is the sort for `GROUP BY date_trunc('day', created_at)` over 250K
rows, spilling to disk (`external merge  Disk: 5016kB`). The overview query stays at ~38 ms
regardless, because it needs `latency_ms` from the heap for the percentile.

**What the dashboard actually runs.** The Overview tiles are "all time", so the dashboard
calls `/stats/overview/` with no `since`. That is a full scan plus a sort, and after the
p95 fix it is one `GROUPING SETS ((method), ())` statement:

```
 GroupAggregate  (actual time=312.510..346.348 rows=4 loops=1)
   Group Key: method
   Group Key: ()
   Buffers: shared hit=11 read=9423, temp read=2748 written=2759
   ->  Sort  (actual time=191.410..237.381 rows=500012 loops=1)
         Sort Method: external merge  Disk: 10976kB
         ->  Seq Scan on enrichment_enrichmentrequest  (actual time=0.019..118.466 rows=500012 loops=1)
 Execution Time: 347.830 ms
```

348 ms per load on 500K rows, cached client-side for 15 s. Acceptable for one dashboard;
it grows linearly with the log, so the first thing to change under real traffic is a daily
rollup table (see below), not another index.

---

## 5. Catalog-gap view: the partial index on unmatched rows

The catalog-gap query groups unmatched rows by normalized descriptor and takes the top
50 by count. 47K of the 500K rows are unmatched, so a plain index on
`normalized_descriptor` would be 90% dead weight; the original design was a partial index
`WHERE method = 'unmatched'`.

**Without the partial index** (falls back to the method index):

```
 Limit  (actual time=25.951..25.963 rows=18 loops=1)
   Buffers: shared hit=9529 read=1
   ->  Sort ... -> HashAggregate (rows=18)
         ->  Bitmap Heap Scan on enrichment_enrichmentrequest  (actual time=4.581..20.745 rows=47228 loops=1)
               Recheck Cond: ((method)::text = 'unmatched'::text)
               Filter: ((normalized_descriptor)::text <> ''::text)
               Heap Blocks: exact=9225
               ->  Bitmap Index Scan on req_method_created_idx  (rows=47350 loops=1)
 Execution Time: 26.070 ms
```

**With the plain partial index:** 26.06 ms, 9,277 buffers. The index scan got cheaper
(301 → 49 index buffers) and it changed nothing, because the query is heap-bound: every
one of the 47K rows is fetched to read `normalized_descriptor` and `id`. A smaller index
on the same access path is not an optimisation.

The fix is to make the index *cover* the query so the heap is never read. The predicate
also moves into the index (`AND normalized_descriptor <> ''`) so the filter disappears:

```sql
CREATE INDEX req_unmatched_norm_idx ON enrichment_enrichmentrequest (normalized_descriptor)
  INCLUDE (id) WHERE method = 'unmatched' AND normalized_descriptor <> '';
```

```
 Limit  (actual time=7.694..7.700 rows=18 loops=1)
   Buffers: shared hit=4 read=259
   ->  Sort  (actual time=7.693..7.697 rows=18 loops=1)
         ->  GroupAggregate  (actual time=0.770..7.672 rows=18 loops=1)
               Group Key: normalized_descriptor
               ->  Index Only Scan using req_unmatched_norm_idx on enrichment_enrichmentrequest  (actual time=0.067..4.630 rows=47230 loops=1)
                     Heap Fetches: 0
                     Buffers: shared hit=1 read=259
 Execution Time: 7.739 ms
```

| | index size | buffers | time |
|---|---:|---:|---:|
| no partial index | – | 9,530 | 26.1 ms |
| partial index `(normalized_descriptor) WHERE unmatched` | 400 kB | 9,277 | 26.1 ms |
| covering partial index `… INCLUDE (id) WHERE unmatched AND <> ''` | 2 MB | 263 | 7.7 ms |

Index-only, pre-sorted by the group key (so `GroupAggregate` instead of a hash), 35x fewer
buffers. Shipped in the same migration as entry 4. Note the `Heap Fetches: 0` depends on
the visibility map being current; a freshly generated table shows a few thousand until
`VACUUM` runs, which autovacuum does on its own.

---

## What I would do next

- Turn on `pg_stat_statements` and tune from the real top-N by total time rather than from
  the queries I expected to be hot.
- A daily rollup table (or a materialized view refreshed by a cron) for the stats pages,
  so the 250K-row sort in entry 4 happens once a day instead of per request.
- Partition `enrichment_enrichmentrequest` by month once it is tens of millions of rows,
  so the daily stats and retention deletes touch one partition.
