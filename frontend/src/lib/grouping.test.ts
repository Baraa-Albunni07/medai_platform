import { describe, expect, it } from "vitest";

import type { Condition, Medication } from "@/lib/api";
import { groupByCode, groupByDrug, isNonDisease } from "@/lib/grouping";

const med = (id: string, code: string, status: string, authored: string): Medication => ({
  id,
  code: { system: "rxnorm", code, display: `Drug ${code}` },
  display: `Drug ${code}`,
  status,
  authored_on: authored,
  requester: null,
  reason: null,
  dosage: null,
});

const condition = (
  id: string,
  code: string,
  display: string,
  status: string,
  kind: string | null = "disorder",
): Condition => ({
  id,
  code: { system: "snomed", code, display },
  display,
  kind,
  clinical_status: status,
  verification_status: "confirmed",
  onset: "2020-01-01T00:00:00Z",
  abatement: null,
});

describe("groupByDrug", () => {
  it("collapses refills of one drug into a single group, keeping the latest order", () => {
    const groups = groupByDrug([
      med("m3", "111", "active", "2026-01-01"),
      med("m2", "111", "stopped", "2025-01-01"),
      med("m1", "222", "stopped", "2024-01-01"),
    ]);

    expect(groups).toHaveLength(2);
    expect(groups[0]).toMatchObject({ orders: 2, active: true, firstOrdered: "2025-01-01", activeIds: ["m3"] });
    expect(groups[0].latest.id).toBe("m3");
    expect(groups[1]).toMatchObject({ orders: 1, active: false });
  });

  it("marks a drug active if any of its orders is active", () => {
    const [group] = groupByDrug([
      med("m2", "111", "stopped", "2026-01-01"),
      med("m1", "111", "active", "2025-01-01"),
    ]);
    expect(group.active).toBe(true);
  });

  it("returns no groups for no medication", () => {
    expect(groupByDrug([])).toEqual([]);
  });
});

describe("groupByCode", () => {
  it("groups recurring diagnoses and counts episodes", () => {
    const groups = groupByCode([
      condition("c3", "444814009", "Viral sinusitis (disorder)", "resolved"),
      condition("c2", "444814009", "Viral sinusitis (disorder)", "resolved"),
      condition("c1", "38341003", "Hypertension (disorder)", "active"),
    ]);

    expect(groups.map((g) => [g.display, g.episodes, g.active])).toEqual([
      ["Viral sinusitis", 2, false],
      ["Hypertension", 1, true],
    ]);
  });
});

describe("isNonDisease", () => {
  it("treats SNOMED findings and situations as non-disease entries", () => {
    expect(isNonDisease(condition("a", "1", "Stress (finding)", "active", "finding"))).toBe(true);
    expect(isNonDisease(condition("b", "2", "Review due (situation)", "active", "situation"))).toBe(true);
    expect(isNonDisease(condition("c", "3", "Asthma (disorder)", "active", "disorder"))).toBe(false);
    expect(isNonDisease(condition("d", "4", "Gingivitis", "active", null))).toBe(false);
  });
});
