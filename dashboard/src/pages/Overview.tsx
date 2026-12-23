import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useDaily, useOverview } from "../api/hooks";
import { METHODS, type Method } from "../api/types";
import StatTile from "../components/StatTile";
import { int, ms, pct, shortDay } from "../format";

const METHOD_COLOR: Record<Method, string> = {
  exact: "var(--c-exact)",
  trigram: "var(--c-trigram)",
  confirmed: "var(--c-confirmed)",
  unmatched: "var(--c-unmatched)",
};
const METHOD_LABEL: Record<Method, string> = {
  exact: "Exact alias",
  trigram: "Trigram",
  confirmed: "Confirmed",
  unmatched: "Unmatched",
};
const AXIS = { fill: "var(--text-muted)", fontSize: 12 };

function RateTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: { day: string; match_rate: number; total: number; matched: number } }> }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="tooltip">
      <div className="t">{shortDay(p.day)}</div>
      <div>
        <strong>{pct(p.match_rate)}</strong> matched
      </div>
      <div className="muted">
        {int(p.matched)} of {int(p.total)} requests
      </div>
    </div>
  );
}

function MethodTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: { method: Method; count: number; share: number } }> }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="tooltip">
      <div className="t">{METHOD_LABEL[p.method]}</div>
      <div>
        <strong>{int(p.count)}</strong> requests · {pct(p.share)}
      </div>
    </div>
  );
}

export default function Overview() {
  const overview = useOverview();
  const daily = useDaily(30);

  if (overview.isError || daily.isError) return <div className="error">Could not load statistics.</div>;
  if (!overview.data || !daily.data) return <div className="center">Loading…</div>;

  const o = overview.data;
  const methodRows = METHODS.map((m) => ({
    method: m,
    label: METHOD_LABEL[m],
    count: o.by_method[m],
    share: o.total ? o.by_method[m] / o.total : 0,
  }));

  return (
    <>
      <h1 className="page-title">Overview</h1>
      <p className="page-sub">How well raw descriptors resolve to catalog merchants.</p>

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <StatTile label="Match rate" value={pct(o.match_rate)} hint={`${int(o.matched)} matched`} />
        <StatTile label="Requests" value={int(o.total)} hint="all time" />
        <StatTile label="Avg latency" value={ms(o.avg_latency_ms)} hint="normalize + match" />
        <StatTile label="p95 latency" value={ms(o.p95_latency_ms)} hint="normalize + match" />
      </div>

      <div className="grid grid-2">
        <div className="card">
          <p className="chart-title">Daily match rate</p>
          <p className="chart-sub">Last 30 days · share of requests resolved to a merchant</p>
          <div style={{ width: "100%", height: 260 }}>
            <ResponsiveContainer>
              <LineChart data={daily.data} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
                <CartesianGrid stroke="var(--grid)" vertical={false} />
                <XAxis dataKey="day" tickFormatter={shortDay} tick={AXIS} axisLine={false} tickLine={false} minTickGap={28} />
                <YAxis domain={[0, 1]} tickFormatter={(v: number) => pct(v, 0)} tick={AXIS} axisLine={false} tickLine={false} width={56} />
                <Tooltip content={<RateTooltip />} cursor={{ stroke: "var(--text-muted)", strokeDasharray: "3 3" }} />
                <Line
                  type="monotone"
                  dataKey="match_rate"
                  stroke="var(--c-exact)"
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4, stroke: "var(--surface)", strokeWidth: 2 }}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <p className="chart-title">Requests by match method</p>
          <p className="chart-sub">All time</p>
          <div style={{ width: "100%", height: 260 }}>
            <ResponsiveContainer>
              <BarChart data={methodRows} layout="vertical" margin={{ top: 4, right: 56, bottom: 0, left: 8 }} barCategoryGap={10}>
                <XAxis type="number" hide />
                <YAxis type="category" dataKey="label" tick={AXIS} axisLine={false} tickLine={false} width={84} />
                <Tooltip content={<MethodTooltip />} cursor={{ fill: "var(--surface-2)" }} />
                <Bar dataKey="count" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                  {methodRows.map((r) => (
                    <Cell key={r.method} fill={METHOD_COLOR[r.method]} />
                  ))}
                  <LabelList dataKey="share" position="right" formatter={(v: number) => pct(v)} style={{ fill: "var(--text)", fontSize: 12 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="legend">
            {methodRows.map((r) => (
              <span key={r.method}>
                <span className="swatch" style={{ background: METHOD_COLOR[r.method] }} />
                {r.label}
              </span>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
