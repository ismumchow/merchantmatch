import { useState } from "react";
import { useMerchantSearch } from "../api/hooks";
import type { Merchant } from "../api/types";

export default function MerchantPicker({
  onPick,
  onCancel,
  busy,
}: {
  onPick: (m: Merchant) => void;
  onCancel: () => void;
  busy?: boolean;
}) {
  const [q, setQ] = useState("");
  const search = useMerchantSearch(q);
  const results = search.data?.results ?? [];

  return (
    <div className="picker">
      <div className="row">
        <input
          className="input"
          autoFocus
          placeholder="Search merchants…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === "Escape" && onCancel()}
          disabled={busy}
        />
        <button className="btn btn-sm" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
      {q.trim().length >= 2 && (
        <div className="picker-list">
          {search.isPending && <div className="center" style={{ padding: 10 }}>Searching…</div>}
          {search.isSuccess && results.length === 0 && (
            <div className="center" style={{ padding: 10 }}>No merchants match.</div>
          )}
          {results.map((m) => (
            <button key={m.id} onClick={() => onPick(m)} disabled={busy}>
              {m.name}
              <span className="cat">{m.category}{m.state ? ` · ${m.city ? `${m.city}, ` : ""}${m.state}` : ""}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
