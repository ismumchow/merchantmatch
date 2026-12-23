import { FormEvent, ReactNode, useEffect, useState } from "react";
import { apiFetch, ApiError, getApiKey, setApiKey } from "../api/client";
import type { WhoAmI } from "../api/types";

type State = { status: "checking" } | { status: "ok"; who: WhoAmI } | { status: "need-key"; error?: string };

export default function ApiKeyGate({
  children,
}: {
  children: (who: WhoAmI, signOut: () => void) => ReactNode;
}) {
  const [state, setState] = useState<State>({ status: "checking" });
  const [draft, setDraft] = useState("");

  const check = async () => {
    if (!getApiKey()) {
      setState({ status: "need-key" });
      return;
    }
    try {
      const who = await apiFetch<WhoAmI>("/whoami/");
      setState({ status: "ok", who });
    } catch (e) {
      setApiKey(null);
      const msg = e instanceof ApiError && e.status === 401 ? "That key was rejected." : "Could not reach the API.";
      setState({ status: "need-key", error: msg });
    }
  };

  useEffect(() => {
    void check();
  }, []);

  if (state.status === "checking") return <div className="center">Checking API key…</div>;

  if (state.status === "ok") {
    return <>{children(state.who, () => setState({ status: "need-key" }))}</>;
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!draft.trim()) return;
    setApiKey(draft.trim());
    setDraft("");
    setState({ status: "checking" });
    void check();
  };

  return (
    <div className="gate">
      <form className="card stack" onSubmit={submit}>
        <div>
          <h1 className="page-title">Merchant Match</h1>
          <p className="page-sub" style={{ marginBottom: 0 }}>
            Enter an API key to open the dashboard. Create one with{" "}
            <code>python manage.py create_api_key --name dashboard</code>.
          </p>
        </div>
        <input
          className="input mono"
          type="password"
          placeholder="X-Api-Key"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          autoFocus
        />
        {state.error && <div className="error">{state.error}</div>}
        <button className="btn btn-primary" type="submit">
          Continue
        </button>
      </form>
    </div>
  );
}
