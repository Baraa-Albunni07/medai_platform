import { describe, expect, it } from "vitest";

import { formatDate } from "@/lib/format";
import { describeQuery, parsePatientQuery } from "@/lib/search";

describe("parsePatientQuery", () => {
  it("treats plain words as a name", () => {
    expect(parsePatientQuery("  Kilback  Brinda ")).toEqual({ name: "Kilback Brinda" });
  });

  it("recognises German and ISO dates of birth", () => {
    expect(parsePatientQuery("27.06.1981")).toEqual({ birthdate: "1981-06-27" });
    expect(parsePatientQuery("7.6.1981")).toEqual({ birthdate: "1981-06-07" });
    expect(parsePatientQuery("1981-06-27")).toEqual({ birthdate: "1981-06-27" });
  });

  it("does not accept impossible dates", () => {
    expect(parsePatientQuery("31.02.2000")).toEqual({ name: "31.02.2000" });
  });

  it("recognises our record numbers and full Synthea ids", () => {
    expect(parsePatientQuery("medai-1a2b3c4d")).toEqual({ identifier: "MEDAI-1A2B3C4D" });
    expect(parsePatientQuery("A66AC766-26D6-8AC4-7B06-C8DB052A4252")).toEqual({
      identifier: "a66ac766-26d6-8ac4-7b06-c8db052a4252",
    });
  });

  it("combines name and date of birth", () => {
    expect(parsePatientQuery("Müller 12.03.1960")).toEqual({ name: "Müller", birthdate: "1960-03-12" });
  });
});

describe("describeQuery", () => {
  it("describes the criteria in German", () => {
    expect(describeQuery({ name: "Müller", birthdate: "1960-03-12" }, formatDate)).toBe(
      "„Müller“, geboren am 12.03.1960",
    );
  });
});
