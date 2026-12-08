import { describe, expect, it } from "vitest";

import { patientPayload, payloadFor } from "@/lib/documentation";
import { coded, number, text, toFormState } from "@/lib/forms";

const form = (entries: Record<string, string | string[]>) => {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) {
    for (const v of Array.isArray(value) ? value : [value]) data.append(key, v);
  }
  return data;
};

describe("reading form fields", () => {
  it("trims text and treats empty fields as missing", () => {
    expect(text(form({ a: "  Muster " }), "a")).toBe("Muster");
    expect(text(form({ a: "   " }), "a")).toBeUndefined();
    expect(text(form({}), "a")).toBeUndefined();
  });

  it("reads numbers written the German way", () => {
    expect(number(form({ t: "37,2" }), "t")).toBe(37.2);
    expect(number(form({ w: "1.234,5" }), "w")).toBe(1234.5);
    expect(number(form({ w: "80.5" }), "w")).toBe(80.5);
    expect(number(form({ w: "abc" }), "w")).toBe("abc"); // backend reports "not a number"
  });

  it("reads catalog-coded fields, free text without a code", () => {
    expect(coded(form({ "c.text": "Asthma", "c.code": "195967001" }), "c")).toEqual({
      text: "Asthma",
      code: "195967001",
    });
    expect(coded(form({ "c.text": "Verdacht auf KHK", "c.code": "" }), "c")).toEqual({
      text: "Verdacht auf KHK",
      code: undefined,
    });
    expect(coded(form({ "c.text": "", "c.code": "" }), "c")).toBeUndefined();
  });
});

describe("payloads", () => {
  it("sends only measured vital signs", () => {
    const body = payloadFor("vitals", form({ systolic: "128", diastolic: "82", temperature: "", pain: "3" }));
    expect(body).toMatchObject({ systolic: 128, diastolic: 82, pain: 3, temperature: undefined });
  });

  it("splits care plan activities by line and collects linked diagnoses", () => {
    const body = payloadFor(
      "careplan",
      form({ title: "Diabetes", activities: "Ernährungsberatung\n\n HbA1c in 3 Monaten ", condition_ids: ["c1", "c2"] }),
    );
    expect(body.activities).toEqual([{ text: "Ernährungsberatung" }, { text: "HbA1c in 3 Monaten" }]);
    expect(body.condition_ids).toEqual(["c1", "c2"]);
  });

  it("takes the LOINC code of a lab result from the code search field", () => {
    expect(payloadFor("lab", form({ "code.code": "4548-4", "code.text": "HbA1c", value: "6,4" }))).toMatchObject({
      code: "4548-4",
      value: 6.4,
    });
  });

  it("builds the patient body from the demographics form", () => {
    expect(patientPayload(form({ family: "Muster", given: "Erika", gender: "female", phone: "" }))).toMatchObject({
      family: "Muster",
      given: "Erika",
      gender: "female",
      phone: undefined,
    });
  });
});

describe("toFormState", () => {
  it("maps backend validation errors to German messages at the right field", () => {
    const state = toFormState(
      {
        status: 422,
        detail: [
          { loc: ["body", "heart_rate"], msg: "x", type: "less_than_equal", ctx: { le: 300 } },
          { loc: ["body", "condition", "text"], msg: "x", type: "missing" },
          { loc: ["body", "temperature"], msg: "x", type: "greater_than_equal", ctx: { ge: 25.5 } },
          { loc: ["body"], msg: "Value error, Blutdruck: systolisch muss größer als diastolisch sein", type: "value_error" },
        ],
      },
      { heart_rate: "1200" },
    );
    expect(state.fieldErrors).toEqual({
      heart_rate: "Wert darf höchstens 300 sein",
      "condition.text": "Pflichtfeld",
      temperature: "Wert muss mindestens 25,5 sein",
    });
    expect(state.formError).toBe("Blutdruck: systolisch muss größer als diastolisch sein");
    expect(state.values).toEqual({ heart_rate: "1200" }); // the form keeps the input
  });

  it("shows the message of a P1 explanation that failed the checks", () => {
    const state = toFormState({ status: 422, detail: { message: "Prüfung nicht bestanden", problems: ["F1 fehlt"] } }, {});
    expect(state.formError).toBe("Prüfung nicht bestanden");
  });

  it("explains conflicts and unreachable servers", () => {
    expect(toFormState({ status: 409, detail: "Bitte neu laden." }, {}).formError).toBe("Bitte neu laden.");
    expect(toFormState({ status: 502, detail: "FHIR server error" }, {}).formError).toMatch(/nicht erreichbar/);
  });
});
