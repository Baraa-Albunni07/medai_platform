// German display formatting, shared by server and client components.
// Times are shown in German local time (Europe/Berlin), fixed rather than the
// viewer's zone, so server and browser render identically.

export const TIME_ZONE = "Europe/Berlin";

const dateFormat = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  timeZone: TIME_ZONE,
});

const dateTimeFormat = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: TIME_ZONE,
});

const monthYearFormat = new Intl.DateTimeFormat("de-DE", {
  month: "short",
  year: "numeric",
  timeZone: TIME_ZONE,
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

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** First 8 characters of a UUID (Synthea ids): short enough to read, unique in
 *  practice. Other ids, e.g. our record numbers "MEDAI-1A2B3C4D", stay complete. */
export function shortId(id: string | null | undefined): string {
  if (!id) return EMPTY;
  return UUID.test(id) ? id.slice(0, 8) : id;
}
