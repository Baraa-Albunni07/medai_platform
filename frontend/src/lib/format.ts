// German display formatting, shared by server and client components.
// All dates are formatted in UTC so server and browser render identically.

const dateFormat = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  timeZone: "UTC",
});

const dateTimeFormat = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

const monthYearFormat = new Intl.DateTimeFormat("de-DE", {
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

const numberFormat = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 2 });

export const EMPTY = "—";

/** "17.03.2024" */
export function formatDate(iso: string | null | undefined): string {
  return iso ? dateFormat.format(new Date(iso)) : EMPTY;
}

/** "17.03.2024, 08:30" */
export function formatDateTime(iso: string | null | undefined): string {
  return iso ? dateTimeFormat.format(new Date(iso)) : EMPTY;
}

/** "März 2024" style axis label */
export function formatMonthYear(time: number): string {
  return monthYearFormat.format(time);
}

/** Lab and vital values: German decimal comma, at most 2 decimals. */
export function formatValue(value: number): string {
  return numberFormat.format(value);
}

/** "Prediabetes (finding)" -> "Prediabetes": the tag is shown separately. */
export function withoutSemanticTag(display: string): string {
  return display.replace(/\s*\([a-z ]+\)\s*$/, "");
}

/** KIS convention: "Kilback, Brinda Heike" */
export function formatPatientName(family: string | null, given: string[], fallback: string): string {
  if (!family) return fallback;
  return given.length ? `${family}, ${given.join(" ")}` : family;
}

/** First 8 characters of a Synthea UUID: short enough to read, unique in practice. */
export function shortId(id: string | null | undefined): string {
  return id ? id.slice(0, 8) : EMPTY;
}
