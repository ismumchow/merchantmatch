export const pct = (x: number, dp = 1) => `${(x * 100).toFixed(dp)}%`;
export const int = (n: number) => n.toLocaleString("en-US");
export const ms = (x: number) => `${x.toFixed(x < 10 ? 1 : 0)} ms`;
export const shortDay = (iso: string) => {
  const d = new Date(`${iso}T00:00:00Z`);
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
};
export const when = (iso: string) =>
  new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
