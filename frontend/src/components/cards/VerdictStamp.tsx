import type { VerdictStatus } from "../../api/types.ts";
import { verdictColorClass, verdictLabel } from "../../lib/verdict.ts";

interface VerdictStampProps {
  verdict: VerdictStatus;
  animate?: boolean;
}

export function VerdictStamp({ verdict, animate = false }: VerdictStampProps) {
  const classes = ["archival-stamp", verdictColorClass(verdict)];
  if (animate) classes.push("stamp-press");
  return <span className={classes.join(" ")}>{verdictLabel(verdict)}</span>;
}
