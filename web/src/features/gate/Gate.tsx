import { pct, usd } from "../../shared/format";
import type { Split } from "../../shared/types";
import styles from "./Gate.module.css";

/** The release decision: each candidate model version on the team's evaluation questions. */
export function Gate({ split }: { split: Split }) {
  const g = split.gates.platform;
  if (!g) return null;
  const fa = split.gates.platform_final_answer_gate?.chosen;
  return (
    <section className={styles.wrap} aria-labelledby="gate-h">
      <h2 id="gate-h">Which model version ships</h2>
      <p className={styles.lead}>A version ships if it answers at most one point worse than production and keeps production's share
        of clean trajectories; the cheapest right answer wins.</p>
      <div className={styles.cards}>
        {Object.entries(g.candidates).map(([v, x]) => (
          <article key={v} className={`${styles.card} ${v === g.chosen ? styles.chosen : ""}`}>
            <h3>{v}</h3>
            <dl>
              <div><dt>Right answers</dt><dd>{pct(x.accuracy, 1)}</dd></div>
              <div><dt>Clean trajectories</dt><dd>{pct(x.trajectory_ok, 1)}</dd></div>
              <div><dt>Spend per 1,000</dt><dd>{usd(x.cost_per_1k_usd)}</dd></div>
            </dl>
            <p className={styles.decision}>
              {v === g.chosen ? "Ships through the trajectory gate" : "Held back"}
              {v === fa && v !== g.chosen ? "; the final-answer gate would ship it" : ""}
            </p>
          </article>
        ))}
      </div>
    </section>
  );
}
