import { describe, expect, it } from "vitest";

import { LANGUAGES, languageOf, localizedRange } from "@/lib/languages";

describe("languages", () => {
  it("covers the five languages the P1 module supports, Arabic right to left", () => {
    expect(LANGUAGES.map((l) => l.code)).toEqual(["de", "en", "tr", "ar", "uk"]);
    expect(LANGUAGES.filter((l) => l.rtl).map((l) => l.code)).toEqual(["ar"]);
  });

  it("falls back to German", () => {
    expect(languageOf(null).code).toBe("de");
    expect(languageOf("xx").code).toBe("de");
  });

  it("localizes one-sided ranges and keeps two-sided ones", () => {
    const en = languageOf("en");
    expect(localizedRange("unter 200 mg/dL", en)).toBe("below 200 mg/dL");
    expect(localizedRange("über 50 mg/dL", en)).toBe("above 50 mg/dL");
    expect(localizedRange("3,5–5,1 mmol/L", en)).toBe("3,5–5,1 mmol/L");
    expect(localizedRange(null, en)).toBeNull();
  });

  it("has every fixed handout text in every language", () => {
    for (const lang of LANGUAGES) {
      const t = lang.handout;
      expect(t.columns).toHaveLength(4);
      expect(Object.values(t.flags).every(Boolean)).toBe(true);
      expect(t.aiNote("medgemma:4b", "Mara Demo", "08.12.2026")).toContain("Mara Demo");
      expect(t.patientLine("Kilback, Brinda", "27.06.1981")).toContain("27.06.1981");
    }
  });
});
