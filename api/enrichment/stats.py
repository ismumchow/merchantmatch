"""Match-rate statistics over the request log.

Raw SQL on purpose: these are the exact statements studied in docs/performance.md, and
percentile_cont has no ORM equivalent.
"""

from datetime import datetime

from django.db import connection

from .models import EnrichmentRequest

METHODS = list(EnrichmentRequest.Method.values)
MATCHED_SQL = "method IN ('exact', 'trigram', 'confirmed')"


def _rate(matched: int, total: int) -> float:
    return round(matched / total, 4) if total else 0.0


def overview(since: datetime | None = None) -> dict:
    where, params = ("WHERE created_at >= %s", [since]) if since else ("", [])
    # GROUPING SETS gives the per-method counts and the whole-population latency
    # percentiles in one scan: the `()` set is the grand total (method IS NULL).
    with connection.cursor() as cur:
        cur.execute(
            f"""
            SELECT method, count(*), avg(latency_ms),
                   percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms)
            FROM enrichment_enrichmentrequest
            {where}
            GROUP BY GROUPING SETS ((method), ())
            """,
            params,
        )
        rows = cur.fetchall()
    by_method = {m: 0 for m in METHODS}
    total, avg_latency, p95 = 0, 0.0, 0.0
    for method, count, avg_ms, p95_ms in rows:
        if method is None:
            total, avg_latency, p95 = count, float(avg_ms or 0), float(p95_ms or 0)
        else:
            by_method[method] = count
    matched = by_method["exact"] + by_method["trigram"] + by_method["confirmed"]
    return {
        "total": total,
        "matched": matched,
        "match_rate": _rate(matched, total),
        "by_method": by_method,
        "avg_latency_ms": round(avg_latency, 2),
        "p95_latency_ms": round(p95, 2),
    }


def daily(days: int = 30) -> list[dict]:
    with connection.cursor() as cur:
        cur.execute(
            f"""
            SELECT date_trunc('day', created_at)::date AS day,
                   count(*) AS total,
                   count(*) FILTER (WHERE {MATCHED_SQL}) AS matched
            FROM enrichment_enrichmentrequest
            WHERE created_at >= now() - make_interval(days => %s)
            GROUP BY day
            ORDER BY day
            """,
            [days],
        )
        return [
            {
                "day": day.isoformat(),
                "total": total,
                "matched": matched,
                "match_rate": _rate(matched, total),
            }
            for day, total, matched in cur.fetchall()
        ]


def top_unmatched(limit: int = 50) -> list[dict]:
    with connection.cursor() as cur:
        cur.execute(
            """
            WITH gaps AS (
                SELECT normalized_descriptor, count(*) AS n, max(id) AS latest_id
                FROM enrichment_enrichmentrequest
                WHERE method = 'unmatched' AND normalized_descriptor <> ''
                GROUP BY normalized_descriptor
                ORDER BY n DESC, latest_id DESC
                LIMIT %s
            )
            SELECT g.normalized_descriptor, g.n, g.latest_id, r.raw_descriptor
            FROM gaps g
            JOIN enrichment_enrichmentrequest r ON r.id = g.latest_id
            ORDER BY g.n DESC, g.latest_id DESC
            """,
            [limit],
        )
        return [
            {
                "normalized_descriptor": norm,
                "count": n,
                "latest_request_id": latest,
                "sample_raw": raw,
            }
            for norm, n, latest, raw in cur.fetchall()
        ]
