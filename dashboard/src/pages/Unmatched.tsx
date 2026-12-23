import { useState } from "react";
import { ApiError } from "../api/client";
import { useConfirm, useUnmatched } from "../api/hooks";
import type { Merchant, UnmatchedRow } from "../api/types";
import MerchantPicker from "../components/MerchantPicker";
import { int } from "../format";

export default function Unmatched() {
  const gaps = useUnmatched(50);
  const confirm = useConfirm();
  const [open, setOpen] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);

  const pick = (row: UnmatchedRow, m: Merchant) => {
    setFlash(null);
    confirm.mutate(
      { requestId: row.latest_request_id, merchantId: m.id },
      {
        onSuccess: (result) => {
          setOpen(null);
          setFlash(`Mapped "${result.alias}" to ${m.name}: ${int(result.updated)} request${result.updated === 1 ? "" : "s"} updated.`);
        },
        // on error: confirm.isError shows the banner and the picker stays open to retry
      },
    );
  };

  return (
    <>
      <h1 className="page-title">Catalog gaps</h1>
      <p className="page-sub">
        Descriptors that resolved to nothing, ranked by how often customers see them. Mapping one teaches the matcher a
        new alias and backfills every logged request with that descriptor.
      </p>

      {flash && (
        <div className="card ok" style={{ marginBottom: 12 }}>
          {flash}
        </div>
      )}
      {confirm.isError && (
        <div className="error" style={{ marginBottom: 12 }}>
          Could not save that mapping
          {confirm.error instanceof ApiError ? ` (${confirm.error.status})` : ""}. Pick again or cancel.
        </div>
      )}

      <div className="card" style={{ padding: 0 }}>
        <table className="tbl">
          <thead>
            <tr>
              <th>Normalized descriptor</th>
              <th>Sample as seen</th>
              <th className="num">Requests</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {gaps.data?.map((row) => (
              <tr key={row.normalized_descriptor}>
                <td className="mono">{row.normalized_descriptor}</td>
                <td className="mono muted">{row.sample_raw}</td>
                <td className="num">{int(row.count)}</td>
                <td style={{ width: 320 }}>
                  {open === row.normalized_descriptor ? (
                    <MerchantPicker
                      busy={confirm.isPending}
                      onCancel={() => setOpen(null)}
                      onPick={(m) => pick(row, m)}
                    />
                  ) : (
                    <button className="btn btn-sm" onClick={() => setOpen(row.normalized_descriptor)}>
                      Map to merchant
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {gaps.isSuccess && gaps.data.length === 0 && (
              <tr><td colSpan={4} className="center">No gaps. Every descriptor resolved.</td></tr>
            )}
          </tbody>
        </table>
        {gaps.isPending && <div className="center">Loading…</div>}
        {gaps.isError && <div className="error" style={{ padding: 16 }}>Could not load catalog gaps.</div>}
      </div>
    </>
  );
}
