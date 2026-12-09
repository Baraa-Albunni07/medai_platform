import { describe, expect, it } from "vitest";

import type { EcgAnalysisFinding } from "./api";
import { defaultFinding, formatPercent, formatPoints, topLeads } from "./ecgAnalysis";

const finding = (code: string, probability: number, threshold: number): EcgAnalysisFinding => ({
  code,
  label: code,
  snomed: null,
  probability,
  threshold,
  positive: probability > threshold,
});

describe("ECG analysis helpers", () => {
  it("formats probabilities and drops the German way", () => {
    expect(formatPercent(0.3949)).toBe("39 %");
    expect(formatPercent(0.003, 1)).toBe("0,3 %");
    expect(formatPoints(0.3)).toBe("−30 Pp");
    expect(formatPoints(-0.04)).toBe("+4 Pp");
    expect(formatPoints(0.001)).toBe("±0 Pp");
  });

  it("highlights the positive finding furthest above its threshold", () => {
    // LBBB: 11 % at a 5 % threshold beats AF: 40 % at 39 %
    const findings = [finding("AF", 0.4, 0.39), finding("LBBB", 0.11, 0.05), finding("ST", 0.1, 0.174)];
    expect(defaultFinding(findings)).toBe("LBBB");
  });

  it("falls back to the most probable finding when none is positive", () => {
    expect(defaultFinding([finding("AF", 0.2, 0.39), finding("SB", 0.25, 0.278)])).toBe("SB");
    expect(defaultFinding([])).toBeNull();
  });

  it("lists the supporting leads, strongest first", () => {
    const evidence = {
      code: "RBBB",
      segment_seconds: 1,
      segments: [],
      leads: [
        { lead: "I", drop: 0.02 },
        { lead: "V1", drop: 0.4 },
        { lead: "V2", drop: -0.1 },
        { lead: "aVR", drop: 0.001 },
      ],
    };
    expect(topLeads(evidence).map((l) => l.lead)).toEqual(["V1", "I"]);
    expect(topLeads(undefined)).toEqual([]);
  });
});
