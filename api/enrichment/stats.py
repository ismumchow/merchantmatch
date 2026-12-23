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
    with connection.cursor() as cur:
        cur.execute(
            f"""
            SELECT method, count(*), avg(latency_ms),
                   percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms)
            FROM enrichment_enrichmentrequest
            {where}
            GROUP BY method
            """,
            params,
        )
        rows = cur.fetchall()
    by_method = {m: 0 for m in METHODS}
    total = weighted_latency = 0.0
    p95_candidates = []
    for method, count, avg_latency, p95 in rows:
        by_method[method] = count
        total += count
        weighted_latency += float(avg_latency or 0) * count
        p95_candidates.append(float(p95 or 0))
    total = int(total)
    matched = by_method["exact"] + by_method["trigram"] + by_method["confirmed"]
    return {
        "total": total,
        "matched": matched,
        "match_rate": _rate(matched, total),
        "by_method": by_method,
        "avg_latency_ms": round(weighted_latency / total, 2) if total else 0.0,
        # Upper bound across method groups; exact per-population p95 would need a second
        # scan and the dashboard only needs the order of magnitude.
        "p95_latency_ms": round(max(p95_candidates), 2) if p95_candidates else 0.0,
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
