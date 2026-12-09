// Presentation helpers for K1 ECG analyses. Pure, so they can be tested and
// used from server and client components.

import type { EcgAnalysis, EcgAnalysisFinding, EcgEvidence, ValidationMetric } from "@/lib/api";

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

/** "93,1 %" with its interval "90,2–95,4", or "–" when undefined (validation table). */
export function formatMetric(metric: ValidationMetric): { value: string; interval: string | null } {
  if (metric.value === null) return { value: "–", interval: null };
  const one = (fraction: number) => (fraction * 100).toFixed(1).replace(".", ",");
  const interval = metric.low !== null && metric.high !== null ? `${one(metric.low)}–${one(metric.high)}` : null;
  return { value: `${one(metric.value)} %`, interval };
}

/** Labels of the findings above their threshold, most probable first. */
export function positiveLabels(analysis: EcgAnalysis): string[] {
  return analysis.findings
    .filter((finding) => finding.positive)
    .sort((a, b) => b.probability - a.probability)
    .map((finding) => finding.label);
}

/**
 * Neutral note for a measured rate of 50-59/min without a bradycardia
 * finding. Below 50/min the K1 module itself warns (a hint); 50-59/min is
 * bradycardia by definition, but the model reports it only below about
 * 50/min (external validation, EVALUATION.md), so this is information, not
 * a warning.
 */
export function bradycardiaNote(analysis: EcgAnalysis): string | null {
  const rate = analysis.rhythm?.heart_rate;
  if (rate == null || rate < 50 || rate >= 60) return null;
  const reported = (code: string) => analysis.findings.some((f) => f.code === code && f.positive);
  if (reported("SB") || reported("AF")) return null;
  return "Frequenz unter 60/min. Das Modell meldet Sinusbradykardie erst etwa unter 50/min (externe Validierung); bitte selbst beurteilen.";
}
