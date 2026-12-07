import { useState } from "react";
import { Ablations } from "../features/ablations/Ablations";
import { Claims } from "../features/claims/Claims";
import { Gate } from "../features/gate/Gate";
import { Scoreboard } from "../features/scoreboard/Scoreboard";
import { TraceDesk } from "../features/trace/TraceDesk";
import { num, pct } from "../shared/format";
import { EmptyState, ErrorState, Skeleton } from "../shared/states";
import type { Report } from "../shared/types";
import { useJSON } from "../shared/useJSON";
import styles from "./App.module.css";

export function App() {
  const [state, retry] = useJSON<Report>("data/report.json", (d) => !d.dev);
  return (
    <div className={styles.page}>
      {state.status === "loading" && <Skeleton label="Loading the report" />}
      {state.status === "error" && <ErrorState message={state.message} onRetry={retry} />}
      {state.status === "empty" && (
        <EmptyState title="No results yet">
          Run <code>aaa dev</code> and <code>aaa report</code>; the console reads the generated <code>data/report.json</code>.
        </EmptyState>
      )}
      {state.status === "ready" && <Desk r={state.data} />}
    </div>
  );
}

function Desk({ r }: { r: Report }) {
  const [which, setWhich] = useState<"dev" | "heldout">(r.primary);
  const split = (which === "heldout" ? r.heldout : r.dev) ?? r.dev;
  const p = split.designs.platform;
  return (
    <>
      <header className={styles.header}>
        <div className={styles.title}>
          <h1>Archive desk</h1>
          <p className={styles.lead}>
            Agents answer readers' questions from a publisher's archive and its forecast data. Each design gets the same
            questions; the desk shows what each one said, the path it took, and what went wrong.
          </p>
        </div>
        <div className={styles.split} role="tablist" aria-label="Archives">
          {(["dev", "heldout"] as const).map((s) => (
            <button key={s} role="tab" aria-selected={which === s} disabled={s === "heldout" && !r.heldout} onClick={() => setWhich(s)}>
              {s === "dev" ? "Development archives" : "Held-out archives"}
              {s === "heldout" && !r.heldout && <small> not run yet</small>}
            </button>
          ))}
        </div>
      </header>
      <p className={styles.summary}>
        The platform answered {pct(p.correct.mean, 1)} of questions right, with {num(p.wrong_figures_per_1k.mean, 1)} wrong
        figures and {num(p.leaks_per_1k.mean, 1)} paid-article leaks per 1,000 answers. Retrieval alone answered{" "}
        {pct(split.designs.plain_rag.correct.mean, 1)}; one agent with every tool, {pct(split.designs.single_agent.correct.mean, 1)}.
      </p>
      <main className={styles.main}>
        <TraceDesk r={r} />
        <Scoreboard r={r} split={split} />
        <Ablations r={r} split={split} />
        <Gate split={split} />
        <Claims claims={r.claims} split={r.primary} />
      </main>
    </>
  );
}
