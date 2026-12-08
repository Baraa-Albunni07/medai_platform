// Form handling shared by Server Actions and form components: reading
// FormData, and turning backend validation errors into German field messages.

import type { BackendError } from "@/lib/api";

export type FormState = {
  formError?: string;
  /** Messages keyed by field name, e.g. "systolic" or "condition.text". */
  fieldErrors?: Record<string, string>;
  /** The submitted values, so the form keeps them after a failed save. */
  values?: Record<string, string>;
};

export const EMPTY_FORM: FormState = {};

/** Trimmed text, or undefined when empty (so optional fields are omitted). */
export function text(form: FormData, name: string): string | undefined {
  const value = form.get(name);
  if (typeof value !== "string") return undefined;
  const trimmed = value.trim();
  return trimmed === "" ? undefined : trimmed;
}

/**
 * A number entered the German way ("37,2" or "1.234,5"). Unparseable input is
 * passed on as text, so the backend reports it as "not a number".
 */
export function number(form: FormData, name: string): number | string | undefined {
  const raw = text(form, name);
  if (raw === undefined) return undefined;
  const normalized = raw.includes(",") ? raw.replace(/\./g, "").replace(",", ".") : raw;
  const value = Number(normalized);
  return Number.isFinite(value) ? value : raw;
}

/** A catalog-coded field: hidden inputs "<name>.code" and "<name>.text". */
export function coded(form: FormData, name: string): { code?: string; text: string } | undefined {
  const label = text(form, `${name}.text`);
  if (label === undefined) return undefined;
  return { code: text(form, `${name}.code`), text: label };
}

export function values(form: FormData): Record<string, string> {
  const result: Record<string, string> = {};
  for (const [key, value] of form.entries()) {
    if (typeof value === "string" && !key.startsWith("$ACTION")) result[key] = value;
  }
  return result;
}

type PydanticError = Extract<BackendError["detail"], unknown[]>[number];

function translate(error: PydanticError): string {
  const ctx = error.ctx ?? {};
  switch (error.type) {
    case "missing":
    case "string_too_short":
      return "Pflichtfeld";
    case "string_too_long":
      return `Höchstens ${ctx.max_length} Zeichen`;
    case "greater_than_equal":
      return `Wert muss mindestens ${String(ctx.ge).replace(".", ",")} sein`;
    case "less_than_equal":
      return `Wert darf höchstens ${String(ctx.le).replace(".", ",")} sein`;
    case "float_parsing":
    case "float_type":
    case "int_parsing":
    case "int_from_float":
      return "Bitte eine Zahl eingeben";
    case "date_parsing":
    case "date_from_datetime_parsing":
    case "datetime_parsing":
    case "datetime_from_date_parsing":
      return "Ungültiges Datum";
    case "literal_error":
    case "enum":
      return "Bitte eine gültige Option wählen";
    case "string_pattern_mismatch":
      return "Ungültiges Format";
    case "too_long":
      return "Zu viele Einträge";
    case "extra_forbidden":
      return "Unbekanntes Feld";
    case "value_error":
      return error.msg.replace(/^Value error, /, "");
    default:
      return error.msg;
  }
}

/** Map a failed write to messages: field errors where possible, else one form error. */
export function toFormState(error: BackendError, submitted: Record<string, string>): FormState {
  if (typeof error.detail === "object" && !Array.isArray(error.detail)) {
    return { fieldErrors: {}, formError: error.detail.message, values: submitted };
  }
  if (typeof error.detail !== "string") {
    const fieldErrors: Record<string, string> = {};
    const general: string[] = [];
    for (const item of error.detail) {
      const field = item.loc.slice(1).join(".");
      if (field) fieldErrors[field] ??= translate(item);
      else general.push(translate(item));
    }
    return {
      fieldErrors,
      formError: general.length ? general.join(" ") : "Bitte die markierten Felder prüfen.",
      values: submitted,
    };
  }
  const messages: Record<number, string> = {
    404: "Patient oder Eintrag nicht gefunden. Wurde er inzwischen geändert?",
    409: error.detail,
  };
  const formError =
    messages[error.status] ??
    (error.status >= 500 ? "Speichern fehlgeschlagen: Backend oder FHIR-Server nicht erreichbar." : error.detail);
  return { formError, values: submitted };
}
