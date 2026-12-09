// Presentation helpers for K1 ECG analyses. Pure, so they can be tested and
// used from server and client components.

import type { EcgAnalysis, EcgAnalysisFinding, EcgEvidence } from "@/lib/api";

/** "39 %" (German decimal comma; digits after it on request). */
export function formatPercent(fraction: number, digits = 0): string {
  return `${(fraction * 100).toFixed(digits).replace(".", ",")} %`;
}

/** A probability drop as percentage points, e.g. "−12 Pp" or "+3 Pp". */
export function formatPoints(drop: number): string {
  const points = Math.round(drop * 100);
  if (points === 0) return "±0 Pp";
  return `${points > 0 ? "−" : "+"}${Math.abs(points)} Pp`;
}

/**
 * The finding to highlight first: the positive one furthest above its
 * threshold (relative), else the most probable one.
 */
export function defaultFinding(findings: EcgAnalysisFinding[]): string | null {
  if (findings.length === 0) return null;
  const positives = findings.filter((f) => f.positive);
  const pool = positives.length ? positives : findings;
  const score = (f: EcgAnalysisFinding) => (positives.length ? f.probability / Math.max(f.threshold, 1e-6) : f.probability);
  return pool.reduce((best, f) => (score(f) > score(best) ? f : best)).code;
}

/** Leads whose hiding lowered the probability most (supporting ones only). */
export function topLeads(evidence: EcgEvidence | undefined, count = 5, noise = 0.005) {
  if (!evidence) return [];
  return [...evidence.leads]
    .filter((l) => l.drop >= noise)
    .sort((a, b) => b.drop - a.drop)
    .slice(0, count);
}

export const isReleased = (analysis: EcgAnalysis) => analysis.status === "final";
