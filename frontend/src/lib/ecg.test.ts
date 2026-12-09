import { describe, expect, it } from "vitest";

import {
  calibrationPath,
  layoutTraces,
  leadChangeMarks,
  median,
  rowBaselines,
  tracePath,
  WIDTH_MM,
  type Signal,
} from "./ecg";

const flat = (value: number, n = 5000): Signal => ({
  samples: Array(n).fill(value),
  rate: 500,
  origin: 0,
  factor: 0.001,
});

describe("median", () => {
  it("handles odd, even and empty lists", () => {
    expect(median([3, 1, 2])).toBe(2);
    expect(median([4, 1, 3, 2])).toBe(2.5);
    expect(median([])).toBe(0);
  });
});

describe("tracePath", () => {
  it("draws 25 mm per second and 10 mm per mV around the median", () => {
    // 4 samples at 500 Hz: 0, 0, 1 mV (1000 units), 0
    const signal: Signal = { samples: [0, 0, 1000, 0], rate: 500, origin: 0, factor: 0.001 };
    const path = tracePath(signal, 0, 1, 5, 15);
    expect(path).toBe("M5.00 15.00L5.05 15.00L5.10 5.00L5.15 15.00");
  });

  it("centres a shifted baseline (display only)", () => {
    expect(tracePath(flat(-690, 2), 0, 1, 0, 15)).toBe("M0.00 15.00L0.05 15.00");
  });

  it("cuts out the requested seconds", () => {
    const path = tracePath(flat(0), 2.5, 5, 0, 15);
    expect(path.split("L")).toHaveLength(1250);
  });
});

describe("layoutTraces", () => {
  const leads = Object.fromEntries(
    ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"].map((l) => [l, flat(0)]),
  );

  it("places 12 segments and the lead II rhythm strip", () => {
    const traces = layoutTraces(leads);
    expect(traces.map((t) => t.lead)).toEqual([
      "I", "aVR", "V1", "V4", "II", "aVL", "V2", "V5", "III", "aVF", "V3", "V6", "II",
    ]);
    // the rhythm strip spans the full 10 s width
    const rhythm = traces[12].path.split("L");
    expect(rhythm).toHaveLength(5000);
    expect(Number(rhythm.at(-1)!.split(" ")[0])).toBeLessThanOrEqual(WIDTH_MM);
  });

  it("skips missing leads", () => {
    const rest = Object.fromEntries(Object.entries(leads).filter(([name]) => name !== "V6"));
    expect(layoutTraces(rest).map((t) => t.lead)).not.toContain("V6");
  });
});

describe("calibration", () => {
  it("is 10 mm (1 mV) high on each of the four rows", () => {
    expect(rowBaselines()).toEqual([15, 45, 75, 105]);
    expect(calibrationPath(15)).toContain("L1 5L4 5");
  });
});

describe("leadChangeMarks", () => {
  it("marks the three lead changes in each of the three grid rows", () => {
    const marks = leadChangeMarks().split("M").filter(Boolean);
    expect(marks).toHaveLength(9);
    expect(marks[0]).toBe("67.5 12V18");
  });
});
