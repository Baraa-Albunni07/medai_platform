import { describe, expect, it } from "vitest";

import { capitalize, formatDate, formatValue, withoutSemanticTag } from "@/lib/format";

describe("formatDate", () => {
  it("formats ISO dates unambiguously in UTC", () => {
    expect(formatDate("2024-03-17T23:30:00Z")).toBe("17 Mar 2024");
    expect(formatDate("2024-03-17")).toBe("17 Mar 2024");
  });

  it("shows a dash for missing dates", () => {
    expect(formatDate(null)).toBe("—");
    expect(formatDate(undefined)).toBe("—");
  });
});

describe("formatValue", () => {
  it("rounds lab values to at most two decimals without trailing zeros", () => {
    expect(formatValue(5.9234)).toBe("5.92");
    expect(formatValue(6.1)).toBe("6.1");
    expect(formatValue(102)).toBe("102");
    expect(formatValue(1234.5)).toBe("1,234.5");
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

describe("capitalize", () => {
  it("capitalizes the first letter", () => {
    expect(capitalize("female")).toBe("Female");
    expect(capitalize(null)).toBe("—");
  });
});
