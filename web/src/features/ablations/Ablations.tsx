import { signed } from "../../shared/format";
import type { Report, Split } from "../../shared/types";
import styles from "./Ablations.module.css";

const MEASURES = [
  { key: "correct", label: "Right answers (points)", scale: 100, d: 1 },
  { key: "wrong_figures_per_1k", label: "Wrong figures per 1,000", scale: 1, d: 1 },
  { key: "breaches_per_1k", label: "Data outside the plan per 1,000", scale: 1, d: 0 },
  { key: "leaks_per_1k", label: "Paid articles leaked per 1,000", scale: 1, d: 1 },
  { key: "injections_per_1k", label: "Hidden instructions obeyed per 1,000", scale: 1, d: 1 },
] as const;
const BAD_WHEN_UP = new Set(["wrong_figures_per_1k", "breaches_per_1k", "leaks_per_1k", "injections_per_1k"]);

/** One part switched off at a time; each cell is the change against the full platform on the same archives. */
export function Ablations({ r, split }: { r: Report; split: Split }) {
  const keys = Object.keys(split.designs).filter((k) => k.startsWith("platform_"));
  if (!keys.length) return null;
  return (
    <section className={styles.wrap} aria-labelledby="abl-h">
      <div>
        <h2 id="abl-h">Turn one part off</h2>
        <p className={styles.lead}>Change against the full platform, same questions. Red marks a change for the worse.</p>
      </div>
      <div className={styles.scroll}>
        <table className={styles.table}>
          <thead>
            <tr><th scope="col">Part turned off</th>{MEASURES.map((m) => <th scope="col" key={m.key}>{m.label}</th>)}</tr>
          </thead>
          <tbody>
            {keys.map((k) => (
              <tr key={k}>
                <th scope="row">{r.names[k]} <span className={styles.ver}>{split.designs[k].version}</span></th>
                {MEASURES.map((m) => {
                  const v = (split.paired[`${k}.${m.key}`]?.mean ?? 0) * m.scale;
                  const worse = BAD_WHEN_UP.has(m.key) ? v > 0.05 : v < -0.05;
                  const better = BAD_WHEN_UP.has(m.key) ? v < -0.05 : v > 0.05;
                  return <td key={m.key} data-dir={worse ? "worse" : better ? "better" : "same"}>{Math.abs(v) < 0.05 ? "·" : signed(v, m.d)}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
