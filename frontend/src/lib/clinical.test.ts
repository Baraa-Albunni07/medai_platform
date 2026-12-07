import { describe, expect, it } from "vitest";

import type { ObservationSeries } from "@/lib/api";
import { findSeries, labGroup, labName, VITAL, vitalName, vitalShortName } from "@/lib/clinical";
import { encounterClassLabel, genderLabel, unitLabel } from "@/lib/labels";

const series = (code: string, display = `LOINC ${code}`): ObservationSeries => ({
  code: { system: "http://loinc.org", code, display },
  display,
  unit: null,
  values: [{ observation_id: "o1", date: "2024-01-01T00:00:00Z", value: 1 }],
  latest: { observation_id: "o1", date: "2024-01-01T00:00:00Z", value: 1 },
});

describe("lab catalog", () => {
  it("maps known LOINC codes to German short names and report sections", () => {
    expect(labName(series("4548-4"))).toBe("HbA1c");
    expect(labGroup(series("4548-4"))).toBe("Stoffwechsel");
    expect(labGroup(series("718-7"))).toBe("Blutbild");
  });

  it("falls back to the LOINC display for unknown codes", () => {
    const unknown = series("99999-9", "Some rare test");
    expect(labName(unknown)).toBe("Some rare test");
    expect(labGroup(unknown)).toBe("Weitere");
  });
});

describe("vital signs", () => {
  it("names vitals in German, with clinical abbreviations", () => {
    expect(vitalName(series(VITAL.heartRate))).toBe("Herzfrequenz");
    expect(vitalShortName(series(VITAL.systolic))).toBe("RR sys");
  });

  it("finds a series by LOINC code", () => {
    const all = [series(VITAL.weight), series(VITAL.bmi)];
    expect(findSeries(all, VITAL.bmi)?.code.code).toBe(VITAL.bmi);
    expect(findSeries(all, VITAL.height)).toBeUndefined();
  });
});

describe("labels", () => {
  it("translates codes and keeps unknown ones visible", () => {
    expect(genderLabel("female")).toBe("weiblich");
    expect(encounterClassLabel("EMER")).toBe("Notfall");
    expect(encounterClassLabel("XYZ")).toBe("XYZ");
    expect(genderLabel(null)).toBe("—");
  });

  it("writes UCUM units the German clinical way", () => {
    expect(unitLabel("mm[Hg]")).toBe("mmHg");
    expect(unitLabel("Cel")).toBe("°C");
    expect(unitLabel("mg/dL")).toBe("mg/dL");
    expect(unitLabel(null)).toBe("");
  });
});
