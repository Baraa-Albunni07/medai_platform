import { describe, expect, it } from "vitest";

import {
  formatDate,
  formatDateTime,
  formatPatientName,
  formatValue,
  shortId,
  withoutSemanticTag,
} from "@/lib/format";

describe("formatDate", () => {
  it("formats ISO dates in German notation and German local time", () => {
    expect(formatDate("2024-03-17T12:00:00Z")).toBe("17.03.2024");
    expect(formatDate("2024-03-17")).toBe("17.03.2024");
    // 23:30 UTC is already the next day in Berlin
    expect(formatDate("2024-03-17T23:30:00Z")).toBe("18.03.2024");
  });

  it("shows a dash for missing dates", () => {
    expect(formatDate(null)).toBe("—");
    expect(formatDate(undefined)).toBe("—");
  });

  it("includes the local time in formatDateTime (CET in winter, CEST in summer)", () => {
    expect(formatDateTime("2024-03-17T08:05:00Z")).toBe("17.03.2024, 09:05");
    expect(formatDateTime("2024-07-17T08:05:00Z")).toBe("17.07.2024, 10:05");
  });
});

describe("formatValue", () => {
  it("uses a decimal comma and at most two decimals", () => {
    expect(formatValue(5.9234)).toBe("5,92");
    expect(formatValue(6.1)).toBe("6,1");
    expect(formatValue(102)).toBe("102");
    expect(formatValue(1234.5)).toBe("1.234,5");
  });
});

describe("withoutSemanticTag", () => {
  it("strips a trailing SNOMED semantic tag", () => {
    expect(withoutSemanticTag("Prediabetes (finding)")).toBe("Prediabetes");
    expect(withoutSemanticTag("Medication review due (situation)")).toBe("Medication review due");
  });

  it("keeps parentheses that are part of the name", () => {
    expect(withoutSemanticTag("Fracture of tooth (traumatic), initial")).toBe(
      "Fracture of tooth (traumatic), initial",
    );
    expect(withoutSemanticTag("Chronic periodontitis")).toBe("Chronic periodontitis");
  });
});

describe("formatPatientName", () => {
  it("puts the family name first, as clinical systems do", () => {
    expect(formatPatientName("Kilback", ["Brinda", "Heike"], "x")).toBe("Kilback, Brinda Heike");
    expect(formatPatientName("Kilback", [], "x")).toBe("Kilback");
    expect(formatPatientName(null, ["Brinda"], "Brinda")).toBe("Brinda");
  });
});

describe("shortId", () => {
  it("shortens UUIDs to eight characters", () => {
    expect(shortId("a66ac766-26d6-8ac4-7b06-c8db052a4252")).toBe("a66ac766");
    expect(shortId("MEDAI-1A2B3C4D")).toBe("MEDAI-1A2B3C4D");
    expect(shortId(null)).toBe("—");
  });
});
