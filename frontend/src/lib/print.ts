// Printing: CSS page margin boxes put the patient's identity and the page
// number on every printed page (the screen banner is hidden in print).

/** Escape text for use inside a CSS double-quoted string. */
export function cssString(text: string): string {
  // Backslash and double quote end or break the string; line breaks are not allowed.
  return text.replace(/[\\"]/g, "\\$&").replace(/[\r\n]+/g, " ");
}

/** @page rules with the patient identity top left and "Seite X von Y" bottom right. */
export function printPageMargins(identity: string): string {
  const font = "font: 9px system-ui, sans-serif;";
  return `@media print { @page {
  margin-top: 16mm;
  @top-left { content: "${cssString(identity)}"; ${font} color: #444; }
  @bottom-right { content: "Seite " counter(page) " von " counter(pages); ${font} color: #444; }
  @bottom-left { content: "MedAI · Forschungsprototyp, synthetische Daten"; ${font} color: #888; }
} }`;
}
