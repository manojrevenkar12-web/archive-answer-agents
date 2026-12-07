import type { Design } from "./types";

const VAR: Record<Design, string> = { plain_rag: "--rag", single_agent: "--agent", platform: "--platform" };

/** Each design's colour comes with a shape, so identity never rests on colour alone. */
export function Mark({ design, size = 12 }: { design: Design; size?: number }) {
  const c = `var(${VAR[design]})`;
  const h = size / 2;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true" style={{ flex: "none" }}>
      {design === "platform" && <circle cx={h} cy={h} r={h - 1} fill={c} />}
      {design === "single_agent" && <path d={`M${h} 1 L${size - 1} ${size - 1} L1 ${size - 1} Z`} fill={c} />}
      {design === "plain_rag" && <rect x={1.5} y={1.5} width={size - 3} height={size - 3} fill={c} />}
    </svg>
  );
}
