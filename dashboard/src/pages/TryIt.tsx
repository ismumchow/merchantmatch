import { FormEvent, useState } from "react";
import { ApiError } from "../api/client";
import { useEnrich } from "../api/hooks";
import type { EnrichmentRequest } from "../api/types";
import MethodBadge from "../components/MethodBadge";
import { ms } from "../format";

const EXAMPLES = [
  "SQ *BLUE BOTTLE COF 4155551234 CA",
  "AMZN Mktp US*2K4FJ8",
  "UBER *TRIP HELP.UBER.COM",
  "DD *DOORDASH CHIPOTLE 855-431-0459 CA",
  "TST* JOES PIZZA #123 NEW YORK NY",
  "POS DEBIT 1234",
].join("\n");

export function ResultCard({ result }: { result: EnrichmentRequest }) {
  const loc = result.location;
  return (
    <div className="card">
      <div className="row-between">
        <span className="mono">{result.raw_descriptor}</span>
        <MethodBadge method={result.method} />
      </div>
      <div className="row" style={{ marginTop: 8, flexWrap: "wrap" }}>
        <span className="muted">normalized</span>
        <span className="mono">{result.normalized_descriptor || "∅"}</span>
        {result.tokens_removed.length > 0 && (
          <span>
            {result.tokens_removed.map((t, i) => (
              <span key={`${t}-${i}`} className="chip">{t}</span>
            ))}
          </span>
        )}
      </div>
      <div className="row" style={{ marginTop: 8, flexWrap: "wrap" }}>
        {result.merchant ? (
          <>
            <strong>{result.merchant.name}</strong>
            <span className="muted">{result.merchant.category}</span>
            {result.matched_alias && result.matched_alias !== result.normalized_descriptor && (
              <span className="muted">
                via <span className="mono">{result.matched_alias}</span>
              </span>
            )}
          </>
        ) : (
          <span className="muted">No merchant found</span>
        )}
        {loc && (loc.city || loc.state) && (
          <span className="muted">· {[loc.city, loc.state].filter(Boolean).join(", ")}</span>
        )}
        <span className="muted" style={{ marginLeft: "auto" }}>
          confidence {result.confidence.toFixed(2)} · {ms(result.latency_ms)}
        </span>
      </div>
    </div>
  );
}

const MAX_LINES = 100;

export default function TryIt() {
  const [text, setText] = useState(EXAMPLES);
  const enrich = useEnrich();
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  const tooMany = lines.length > MAX_LINES;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (lines.length && !tooMany) enrich.mutate(lines);
  };

  const errorText =
    enrich.error instanceof ApiError
      ? `Request rejected (${enrich.error.status}): ${JSON.stringify(enrich.error.body)}`
      : enrich.isError
        ? "Could not reach the API."
        : null;

  return (
    <>
      <h1 className="page-title">Try it</h1>
      <p className="page-sub">One descriptor per line (up to {MAX_LINES}). Each call is logged like real traffic.</p>
      <form className="stack" onSubmit={submit}>
        <textarea className="input" value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} />
        <div className="row">
          <button className="btn btn-primary" type="submit" disabled={enrich.isPending || tooMany || lines.length === 0}>
            {enrich.isPending ? "Enriching…" : "Enrich"}
          </button>
          {tooMany ? (
            <span className="error">
              {lines.length} lines; the batch endpoint takes at most {MAX_LINES}. Remove some to continue.
            </span>
          ) : (
            <span className="muted">Struck-through chips are the tokens the normalizer removed.</span>
          )}
        </div>
      </form>
      {errorText && <div className="error" style={{ marginTop: 12 }}>{errorText}</div>}
      {enrich.data && (
        <div className="stack" style={{ marginTop: 16 }}>
          {enrich.data.map((r) => (
            <ResultCard key={r.id} result={r} />
          ))}
        </div>
      )}
    </>
  );
}
