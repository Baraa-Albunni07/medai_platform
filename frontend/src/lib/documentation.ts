// What each documentation form sends to the backend, and where the user lands
// after saving. Pure functions over FormData, unit-tested.

import { coded, number, text } from "@/lib/forms";
import type { Area } from "@/lib/permissions";

export const DOC_KINDS = [
  "encounter",
  "vitals",
  "lab",
  "condition",
  "allergy",
  "medication",
  "careplan",
  "note",
] as const;

export type DocKind = (typeof DOC_KINDS)[number];

export const isDocKind = (value: string): value is DocKind => (DOC_KINDS as readonly string[]).includes(value);

/** endpoint: backend path segment, which is also the permission area (see lib/permissions). */
export const DOC_META: Record<DocKind, { title: string; endpoint: Area; tab: string }> = {
  encounter: { title: "Besuch / Aufnahme", endpoint: "encounters", tab: "/encounters" },
  vitals: { title: "Vitalwerte erfassen", endpoint: "vitals", tab: "/vitals" },
  lab: { title: "Laborwert eingeben", endpoint: "labs", tab: "/labs" },
  condition: { title: "Diagnose erfassen", endpoint: "conditions", tab: "/conditions" },
  allergy: { title: "Allergie / Unverträglichkeit", endpoint: "allergies", tab: "" },
  medication: { title: "Verordnung", endpoint: "medications", tab: "/medications" },
  careplan: { title: "Behandlungsplan", endpoint: "careplans", tab: "/careplans" },
  note: { title: "Notiz / Befundtext", endpoint: "notes", tab: "/notes" },
};

/** JSON body for a documentation form. Empty fields are omitted. */
export function payloadFor(kind: DocKind, form: FormData): Record<string, unknown> {
  const encounter_id = text(form, "encounter_id");
  switch (kind) {
    case "encounter":
      return {
        class_code: text(form, "class_code"),
        type: coded(form, "type"),
        reason: coded(form, "reason"),
        start: text(form, "start"),
      };
    case "vitals":
      return {
        effective: text(form, "effective"),
        encounter_id,
        systolic: number(form, "systolic"),
        diastolic: number(form, "diastolic"),
        heart_rate: number(form, "heart_rate"),
        respiratory_rate: number(form, "respiratory_rate"),
        temperature: number(form, "temperature"),
        oxygen_saturation: number(form, "oxygen_saturation"),
        weight: number(form, "weight"),
        height: number(form, "height"),
        pain: number(form, "pain"),
      };
    case "lab":
      return {
        code: text(form, "code.code"),
        value: number(form, "value"),
        effective: text(form, "effective"),
        encounter_id,
      };
    case "condition":
      return {
        condition: coded(form, "condition"),
        clinical_status: text(form, "clinical_status"),
        onset: text(form, "onset"),
        abatement: text(form, "abatement"),
        note: text(form, "note"),
        encounter_id,
      };
    case "allergy":
      return {
        substance: coded(form, "substance"),
        category: text(form, "category"),
        criticality: text(form, "criticality"),
        reaction: text(form, "reaction"),
        severity: text(form, "severity"),
      };
    case "medication":
      return {
        medication: coded(form, "medication"),
        dosage: text(form, "dosage"),
        reason_condition_id: text(form, "reason_condition_id"),
        reason_text: text(form, "reason_text"),
        start: text(form, "start"),
        encounter_id,
      };
    case "careplan":
      return {
        title: text(form, "title"),
        description: text(form, "description"),
        // One activity per line of the textarea
        activities: (text(form, "activities") ?? "")
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean)
          .map((line) => ({ text: line })),
        start: text(form, "start"),
        end: text(form, "end"),
        condition_ids: form.getAll("condition_ids").filter((v): v is string => typeof v === "string" && v !== ""),
      };
    case "note":
      return {
        title: text(form, "title"),
        kind: text(form, "kind"),
        text: text(form, "text"),
        encounter_id,
      };
  }
}

export function patientPayload(form: FormData): Record<string, unknown> {
  return {
    family: text(form, "family"),
    given: text(form, "given"),
    gender: text(form, "gender"),
    birth_date: text(form, "birth_date"),
    phone: text(form, "phone"),
    address_line: text(form, "address_line"),
    postal_code: text(form, "postal_code"),
    city: text(form, "city"),
    country: text(form, "country"),
    language: text(form, "language"),
    marital_status: text(form, "marital_status"),
  };
}
