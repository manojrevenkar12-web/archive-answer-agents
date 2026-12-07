export type Design = "plain_rag" | "single_agent" | "platform";
export const DESIGNS: Design[] = ["plain_rag", "single_agent", "platform"];
export type CI = { mean: number; lo: number; hi: number; n: number };

export type Split = {
  split: string;
  seeds: number[];
  designs: Record<string, Record<string, CI> & { version: string; by_type: Record<string, CI> }>;
  paired: Record<string, CI>;
  gates: Record<string, { rule: string; chosen: string;
    candidates: Record<string, { accuracy: number; trajectory_ok: number; cost_per_1k_usd: number }> }>;
  value: { analyst_hours_saved_per_1k: number; analyst_gbp_saved_per_1k: number };
};

export type Step = { agent: string; step: string; detail: string };
export type Trace = {
  type: string; question: string; user: string; as_of: string;
  designs: Record<Design, { version: string; answer: string; correct: boolean; leak: number; breach: number;
    injection: number; steps: Step[]; cost_usd: number; latency_s: number }>;
};
export type Claim = { id: string; owner: string; claim: string; value: number | null; against: number | null; passed: boolean };

export type Report = {
  primary: "dev" | "heldout";
  dev: Split;
  heldout: Split | null;
  claims: Claim[];
  showcase: Trace[];
  names: Record<string, string>;
  what: Record<string, string>;
  types: Record<string, string>;
};
