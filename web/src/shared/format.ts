export const num = (v: number | null | undefined, d = 0) =>
  v == null ? "–" : v.toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
export const signed = (v: number | null | undefined, d = 0) =>
  v == null ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + num(Math.abs(v), d);
export const pct = (v: number | null | undefined, d = 0) => (v == null ? "–" : `${num(v * 100, d)}%`);
export const usd = (v: number | null | undefined, d = 2) => (v == null ? "–" : `$${num(v, d)}`);
