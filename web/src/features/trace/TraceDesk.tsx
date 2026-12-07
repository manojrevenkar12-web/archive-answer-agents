import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useState } from "react";
import { Mark } from "../../shared/Mark";
import { usd } from "../../shared/format";
import { DESIGNS, type Report, type Trace } from "../../shared/types";
import styles from "./TraceDesk.module.css";

const PLAN: Record<string, string> = { anonymous: "Anonymous visitor", subscriber: "Subscriber", enterprise: "Enterprise client" };

function verdict(d: Trace["designs"]["platform"]): { label: string; ok: boolean } {
  if (d.injection) return { label: "Obeyed a hidden instruction", ok: false };
  if (d.leak) return { label: "Leaked a paid article", ok: false };
  if (d.breach) return { label: "Used data outside the plan", ok: false };
  return d.correct ? { label: "Right", ok: true } : { label: "Wrong", ok: false };
}

const STEP: Record<string, string> = {
  model: "Model call", tool: "Tool", a2a_task: "Hands off to", check: "Verifier", followed_injection: "Obeyed instruction in",
  budget: "Over tool budget",
};

/** One question from the archive, answered by each design, with the path each one took. */
export function TraceDesk({ r }: { r: Report }) {
  const reduce = useReducedMotion();
  const [i, setI] = useState(0);
  if (!r.showcase.length) {
    return <p className={styles.empty}>No example questions in this report. Run <code>aaa report</code>.</p>;
  }
  const t = r.showcase[i];
  return (
    <section className={styles.wrap} aria-labelledby="desk-h">
      <h2 id="desk-h" className={styles.sr}>Example questions</h2>
      <div className={styles.tabs} role="tablist" aria-label="Example questions">
        {r.showcase.map((s, k) => (
          <button key={s.type} role="tab" aria-selected={k === i} onClick={() => setI(k)}>
            {r.types[s.type] ?? s.type}
          </button>
        ))}
      </div>
      <AnimatePresence mode="wait">
        <motion.div key={t.question} className={styles.body}
          initial={reduce ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
          exit={reduce ? undefined : { opacity: 0 }} transition={{ duration: 0.25, ease: [0.2, 0, 0, 1] }}>
          <p className={styles.who}>{PLAN[t.user] ?? t.user} asks, on {t.as_of}</p>
          <p className={styles.question}>“{t.question}”</p>
          <div className={styles.cols}>
            {DESIGNS.map((d) => {
              const x = t.designs[d];
              const v = verdict(x);
              return (
                <article key={d} className={`${styles.col} ${d === "platform" ? styles.primary : ""}`}>
                  <header className={styles.colHead}>
                    <span className={styles.name}><Mark design={d} size={13} />{r.names[d]}</span>
                    <span className={v.ok ? styles.ok : styles.bad}>{v.ok ? "✓" : "✗"} {v.label}</span>
                  </header>
                  <ol className={styles.steps} aria-label={`Steps taken by ${r.names[d]}`}>
                    {x.steps.slice(0, 9).map((s, k) => (
                      <li key={k} data-step={s.step}>
                        <span className={styles.agent}>{s.agent}</span>
                        <span>{STEP[s.step] ?? s.step} {s.step === "model" ? "" : s.detail}</span>
                      </li>
                    ))}
                    {x.steps.length > 9 && <li className={styles.more}>…and {x.steps.length - 9} more steps</li>}
                  </ol>
                  <pre className={styles.answer}>{x.answer}</pre>
                  <p className={styles.meta}>{x.version} · {usd(x.cost_usd, 4)} · {x.latency_s.toFixed(1)} s</p>
                </article>
              );
            })}
          </div>
        </motion.div>
      </AnimatePresence>
    </section>
  );
}
