// Display formatting shared by server and client components.
// Dates use "17 Mar 2024": unambiguous for both US and European readers.

const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

export function formatDate(iso: string | null | undefined): string {
  return iso ? dateFormat.format(new Date(iso)) : "—";
}

export function formatValue(value: number): string {
  // Lab values: at most 2 decimals, no trailing zeros.
  return Number(value.toFixed(2)).toLocaleString("en-US");
}

export function capitalize(text: string | null | undefined): string {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "—";
}

/** "Prediabetes (finding)" -> "Prediabetes": the tag is shown separately. */
export function withoutSemanticTag(display: string): string {
  return display.replace(/\s*\([a-z ]+\)\s*$/, "");
}
