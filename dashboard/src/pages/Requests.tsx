import { useState } from "react";
import { useRequests } from "../api/hooks";
import { METHODS, type Method } from "../api/types";
import MethodBadge from "../components/MethodBadge";
import { ms, when } from "../format";

type Filter = "" | Method;

export default function Requests() {
  const [filter, setFilter] = useState<Filter>("");
  const q = useRequests(filter);
  const rows = q.data?.pages.flatMap((p) => p.results) ?? [];

  return (
    <>
      <h1 className="page-title">Requests</h1>
      <p className="page-sub">Every enrichment call, newest first. Paged by cursor, so page 5,000 costs the same as page 1.</p>

      <div className="row-between" style={{ marginBottom: 12 }}>
        <div className="seg" role="tablist" aria-label="Filter by method">
          {(["", ...METHODS] as Filter[]).map((m) => (
            <button key={m || "all"} className={filter === m ? "active" : ""} onClick={() => setFilter(m)}>
              {m || "All"}
            </button>
          ))}
        </div>
        <span className="muted">{rows.length.toLocaleString()} loaded</span>
      </div>

      <div className="card" style={{ padding: 0, overflowX: "auto" }}>
        <table className="tbl">
          <thead>
            <tr>
              <th>When</th>
              <th>Descriptor</th>
              <th>Merchant</th>
              <th>Method</th>
              <th className="num">Confidence</th>
              <th className="num">Latency</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="muted" style={{ whiteSpace: "nowrap" }}>{when(r.created_at)}</td>
                <td>
                  <span className="mono">{r.raw_descriptor}</span>
                  {r.normalized_descriptor !== r.raw_descriptor && (
                    <>
                      <span className="arrow">→</span>
                      <span className="mono muted">{r.normalized_descriptor || "∅"}</span>
                    </>
                  )}
                </td>
                <td>
                  {r.merchant ? (
                    <>
                      {r.merchant.name} <span className="muted">· {r.merchant.category}</span>
                    </>
                  ) : (
                    <span className="muted">—</span>
                  )}
                </td>
                <td><MethodBadge method={r.method} /></td>
                <td className="num">{r.confidence.toFixed(2)}</td>
                <td className="num muted">{ms(r.latency_ms)}</td>
              </tr>
            ))}
            {q.isSuccess && rows.length === 0 && (
              <tr><td colSpan={6} className="center">No requests yet.</td></tr>
            )}
          </tbody>
        </table>
        {q.isError && <div className="error" style={{ padding: 16 }}>Could not load requests.</div>}
        <div className="center" style={{ padding: 16 }}>
          {q.isPending && "Loading…"}
          {q.hasNextPage && (
            <button className="btn" disabled={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>
              {q.isFetchingNextPage ? "Loading…" : "Load more"}
            </button>
          )}
          {q.isSuccess && !q.hasNextPage && rows.length > 0 && <span className="muted">End of log</span>}
        </div>
      </div>
    </>
  );
}
