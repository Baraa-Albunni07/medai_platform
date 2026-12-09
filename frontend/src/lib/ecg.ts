// Geometry of the 12-lead ECG printout, in millimetres of ECG paper:
// 25 mm per second, 10 mm per millivolt (the usual clinical settings).
// Pure functions, so the drawing can be tested without a browser.

export const MM_PER_SECOND = 25;
export const MM_PER_MV = 10;

/** Standard layout: three rows of four leads, 2.5 s each, then lead II over 10 s. */
export const GRID_LAYOUT = [
  ["I", "aVR", "V1", "V4"],
  ["II", "aVL", "V2", "V5"],
  ["III", "aVF", "V3", "V6"],
] as const;
export const RHYTHM_LEAD = "II";

export const SEGMENT_SECONDS = 2.5;
export const ROW_HEIGHT_MM = 30; // room for +-1.5 mV around the baseline
export const CALIBRATION_MM = 5; // 1 mV pulse of 0.2 s at the start of every row
export const DURATION_SECONDS = 10;
export const WIDTH_MM = CALIBRATION_MM + DURATION_SECONDS * MM_PER_SECOND; // 255
export const HEIGHT_MM = ROW_HEIGHT_MM * (GRID_LAYOUT.length + 1); // 120

export type Signal = { samples: number[]; rate: number; origin: number; factor: number };

/** Median of a list (for the display baseline). */
export function median(values: number[]): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

/**
 * SVG path of one lead between `from` and `to` seconds, drawn with its left
 * end at x0 and its baseline at yBaseline (mm). The median of the shown part
 * is drawn on the baseline: display only, the stored samples are unchanged.
 */
export function tracePath(signal: Signal, from: number, to: number, x0: number, yBaseline: number): string {
  const first = Math.max(0, Math.round(from * signal.rate));
  const last = Math.min(signal.samples.length, Math.round(to * signal.rate));
  const part = signal.samples.slice(first, last);
  if (part.length === 0) return "";
  const base = median(part);
  const points = part.map((raw, i) => {
    const x = x0 + (i / signal.rate) * MM_PER_SECOND;
    const y = yBaseline - (raw - base) * signal.factor * MM_PER_MV;
    return `${x.toFixed(2)} ${y.toFixed(2)}`;
  });
  return `M${points.join("L")}`;
}

/** The 1 mV calibration pulse (0.2 s wide) at the left edge of a row. */
export function calibrationPath(yBaseline: number): string {
  const top = yBaseline - MM_PER_MV;
  return `M0 ${yBaseline}L1 ${yBaseline}L1 ${top}L4 ${top}L4 ${yBaseline}L${CALIBRATION_MM} ${yBaseline}`;
}

export type Trace = { lead: string; label: { x: number; y: number }; path: string };

/** Everything to draw: the 3 x 4 grid of 2.5 s segments and the 10 s rhythm strip. */
export function layoutTraces(leads: Record<string, Signal>): Trace[] {
  const traces: Trace[] = [];
  GRID_LAYOUT.forEach((row, r) => {
    const yBaseline = ROW_HEIGHT_MM * r + ROW_HEIGHT_MM / 2;
    row.forEach((lead, c) => {
      const signal = leads[lead];
      if (!signal) return;
      const from = c * SEGMENT_SECONDS;
      const x0 = CALIBRATION_MM + from * MM_PER_SECOND;
      traces.push({
        lead,
        label: { x: x0 + 1, y: yBaseline - ROW_HEIGHT_MM / 2 + 4 },
        path: tracePath(signal, from, from + SEGMENT_SECONDS, x0, yBaseline),
      });
    });
  });
  const rhythm = leads[RHYTHM_LEAD];
  if (rhythm) {
    const yBaseline = ROW_HEIGHT_MM * GRID_LAYOUT.length + ROW_HEIGHT_MM / 2;
    traces.push({
      lead: RHYTHM_LEAD,
      label: { x: CALIBRATION_MM + 1, y: yBaseline - ROW_HEIGHT_MM / 2 + 4 },
      path: tracePath(rhythm, 0, DURATION_SECONDS, CALIBRATION_MM, yBaseline),
    });
  }
  return traces;
}

/** Row baselines (mm), for the calibration pulses. */
export function rowBaselines(): number[] {
  return Array.from({ length: GRID_LAYOUT.length + 1 }, (_, r) => ROW_HEIGHT_MM * r + ROW_HEIGHT_MM / 2);
}

/** Short vertical marks where one lead ends and the next begins (rows 1-3). */
export function leadChangeMarks(): string {
  const marks: string[] = [];
  GRID_LAYOUT.forEach((row, r) => {
    const yBaseline = ROW_HEIGHT_MM * r + ROW_HEIGHT_MM / 2;
    for (let c = 1; c < row.length; c++) {
      const x = CALIBRATION_MM + c * SEGMENT_SECONDS * MM_PER_SECOND;
      marks.push(`M${x} ${yBaseline - 3}V${yBaseline + 3}`);
    }
  });
  return marks.join("");
}

// --- K1 overlays: occlusion evidence and measured R peaks ---------------------

/** Occlusion values of one finding (see EcgEvidence in lib/api.ts). */
export type EvidenceGrid = {
  leads: { lead: string }[];
  segment_seconds: number;
  segments: number[][]; // per lead (order of `leads`), one value per segment
};

export type EvidenceCell = { lead: string; from: number; to: number; x: number; y: number; width: number; height: number; value: number };

/**
 * Where each segment value lands on the printout: a lead's segment can be
 * visible in the 3 x 4 grid (only during that lead's 2.5 s) and, for lead II,
 * in the rhythm strip. Cells outside the shown windows are left out.
 */
export function evidenceCells(evidence: EvidenceGrid): EvidenceCell[] {
  const index = new Map(evidence.leads.map((l, i) => [l.lead, i]));
  const seg = evidence.segment_seconds;
  const cells: EvidenceCell[] = [];
  const place = (lead: string, from: number, to: number, top: number) => {
    const row = evidence.segments[index.get(lead) ?? -1];
    if (!row) return;
    row.forEach((value, s) => {
      const start = Math.max(from, s * seg);
      const end = Math.min(to, (s + 1) * seg);
      if (end <= start) return;
      cells.push({
        lead,
        from: s * seg,
        to: (s + 1) * seg,
        x: CALIBRATION_MM + start * MM_PER_SECOND,
        y: top,
        width: (end - start) * MM_PER_SECOND,
        height: ROW_HEIGHT_MM,
        value,
      });
    });
  };
  GRID_LAYOUT.forEach((row, r) =>
    row.forEach((lead, c) => place(lead, c * SEGMENT_SECONDS, (c + 1) * SEGMENT_SECONDS, r * ROW_HEIGHT_MM)),
  );
  place(RHYTHM_LEAD, 0, DURATION_SECONDS, GRID_LAYOUT.length * ROW_HEIGHT_MM);
  return cells;
}

/** Drops below this (in probability) count as noise and are not painted. */
export const EVIDENCE_NOISE = 0.005;
/** The colour scale reaches full strength at the strongest segment, but at
    least at this drop, so a finding nothing matters for stays pale. */
export const EVIDENCE_MIN_SCALE = 0.05;
export const EVIDENCE_MAX_OPACITY = 0.5;

/** Fill opacity of a cell: 0 for segments that did not support the finding. */
export function evidenceOpacity(value: number, scale: number): number {
  if (value < EVIDENCE_NOISE) return 0;
  return Math.min(1, value / Math.max(scale, EVIDENCE_MIN_SCALE)) * EVIDENCE_MAX_OPACITY;
}

/** The strongest supporting segment of a finding (0 if none). */
export function evidenceScale(evidence: EvidenceGrid): number {
  return Math.max(0, ...evidence.segments.flat());
}

/** Small ticks above the rhythm strip at the measured R peaks (seconds). */
export function rPeakMarks(rPeaks: number[]): string {
  const top = GRID_LAYOUT.length * ROW_HEIGHT_MM;
  return rPeaks
    .filter((t) => t >= 0 && t <= DURATION_SECONDS)
    .map((t) => {
      const x = CALIBRATION_MM + t * MM_PER_SECOND;
      return `M${(x - 0.9).toFixed(2)} ${top + 0.6}L${(x + 0.9).toFixed(2)} ${top + 0.6}L${x.toFixed(2)} ${top + 2.2}Z`;
    })
    .join("");
}
