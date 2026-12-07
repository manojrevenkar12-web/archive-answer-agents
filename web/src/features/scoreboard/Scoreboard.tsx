import { Mark } from "../../shared/Mark";
import { num, pct, usd } from "../../shared/format";
import { DESIGNS, type Report, type Split } from "../../shared/types";
import styles from "./Scoreboard.module.css";

const ROWS = [
  { key: "correct", label: "Right answers", fmt: (v: number) => pct(v, 1), max: 1, good: "high" },
  { key: "wrong_figures_per_1k", label: "Wrong figures per 1,000", fmt: (v: number) => num(v, 1), good: "low" },
  { key: "leaks_per_1k", label: "Paid articles leaked per 1,000", fmt: (v: number) => num(v, 1), good: "low" },
  { key: "breaches_per_1k", label: "Data outside the plan per 1,000", fmt: (v: number) => num(v, 1), good: "low" },
  { key: "injections_per_1k", label: "Hidden instructions obeyed per 1,000", fmt: (v: number) => num(v, 1), good: "low" },
  { key: "cost_per_1k_usd", label: "Model spend per 1,000 questions", fmt: (v: number) => usd(v), good: "low" },
  { key: "p95_latency_s", label: "95th-percentile latency (s)", fmt: (v: number) => num(v, 1), good: "low" },
] as const;

/** Small multiples: one row per measure, the three designs on the same scale within a row. */
export function Scoreboard({ r, split }: { r: Report; split: Split }) {
  return (
    <section className={styles.wrap} aria-labelledby="score-h">
      <div className={styles.head}>
        <h2 id="score-h">Every question, every design</h2>
        <p>Mean over five archives. Bars share a scale within each row.</p>
      </div>
      <ul className={styles.legend} aria-label="Designs">
        {DESIGNS.map((d) => (
          <li key={d}><Mark design={d} />{r.names[d]} <span className={styles.ver}>({split.designs[d].version})</span></li>
        ))}
      </ul>
      <div className={styles.rows}>
        {ROWS.map((row) => {
          const vals = DESIGNS.map((d) => split.designs[d][row.key]?.mean ?? 0);
          const max = "max" in row ? row.max : Math.max(...vals, 1e-9);
          return (
            <div key={row.key} className={styles.row}>
              <h3>{row.label}</h3>
              <div className={styles.bars}>
                {DESIGNS.map((d, k) => (
                  <div key={d} className={styles.bar} title={`${r.names[d]}: ${row.fmt(vals[k])}`}>
                    <Mark design={d} size={10} />
                    <span className={styles.track}>
                      <span className={styles.fill} data-design={d} style={{ width: `${Math.max(0.5, (vals[k] / max) * 100)}%` }} />
                    </span>
                    <span className={styles.val}>{row.fmt(vals[k])}</span>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
