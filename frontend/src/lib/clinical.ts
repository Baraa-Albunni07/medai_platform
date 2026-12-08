// Clinical catalogs: German short names and report sections for the LOINC
// codes Synthea produces. Unknown codes fall back to the LOINC display text.

import type { ObservationSeries } from "@/lib/api";

export type LabGroup =
  | "Elektrolyte"
  | "Niere"
  | "Stoffwechsel"
  | "Lipide"
  | "Blutbild"
  | "Differentialblutbild"
  | "Leber"
  | "Gerinnung"
  | "Urin"
  | "Weitere";

export const LAB_GROUP_ORDER: LabGroup[] = [
  "Stoffwechsel",
  "Elektrolyte",
  "Niere",
  "Lipide",
  "Leber",
  "Blutbild",
  "Differentialblutbild",
  "Gerinnung",
  "Urin",
  "Weitere",
];

const LABS: Record<string, [string, LabGroup]> = {
  "2339-0": ["Glukose (Blut)", "Stoffwechsel"],
  "2345-7": ["Glukose (Serum)", "Stoffwechsel"],
  "4548-4": ["HbA1c", "Stoffwechsel"],
  "2947-0": ["Natrium (Blut)", "Elektrolyte"],
  "2951-2": ["Natrium (Serum)", "Elektrolyte"],
  "6298-4": ["Kalium (Blut)", "Elektrolyte"],
  "2823-3": ["Kalium (Serum)", "Elektrolyte"],
  "2069-3": ["Chlorid (Blut)", "Elektrolyte"],
  "2075-0": ["Chlorid (Serum)", "Elektrolyte"],
  "49765-1": ["Calcium (Blut)", "Elektrolyte"],
  "17861-6": ["Calcium (Serum)", "Elektrolyte"],
  "20565-8": ["CO₂ gesamt (Blut)", "Elektrolyte"],
  "2028-9": ["CO₂ gesamt (Serum)", "Elektrolyte"],
  "38483-4": ["Kreatinin (Blut)", "Niere"],
  "2160-0": ["Kreatinin (Serum)", "Niere"],
  "6299-2": ["Harnstoff-N (Blut)", "Niere"],
  "3094-0": ["Harnstoff-N (Serum)", "Niere"],
  "33914-3": ["eGFR (MDRD)", "Niere"],
  "14959-1": ["Albumin/Kreatinin (Urin)", "Niere"],
  "2093-3": ["Cholesterin gesamt", "Lipide"],
  "2571-8": ["Triglyceride", "Lipide"],
  "18262-6": ["LDL-Cholesterin", "Lipide"],
  "2085-9": ["HDL-Cholesterin", "Lipide"],
  "718-7": ["Hämoglobin", "Blutbild"],
  "4544-3": ["Hämatokrit", "Blutbild"],
  "20570-8": ["Hämatokrit (berechnet)", "Blutbild"],
  "6690-2": ["Leukozyten", "Blutbild"],
  "789-8": ["Erythrozyten", "Blutbild"],
  "777-3": ["Thrombozyten", "Blutbild"],
  "787-2": ["MCV", "Blutbild"],
  "785-6": ["MCH", "Blutbild"],
  "786-4": ["MCHC", "Blutbild"],
  "788-0": ["RDW", "Blutbild"],
  "32207-3": ["PDW", "Blutbild"],
  "32623-1": ["MPV", "Blutbild"],
  "770-8": ["Neutrophile %", "Differentialblutbild"],
  "736-9": ["Lymphozyten %", "Differentialblutbild"],
  "5905-5": ["Monozyten %", "Differentialblutbild"],
  "713-8": ["Eosinophile %", "Differentialblutbild"],
  "706-2": ["Basophile %", "Differentialblutbild"],
  "751-8": ["Neutrophile abs.", "Differentialblutbild"],
  "731-0": ["Lymphozyten abs.", "Differentialblutbild"],
  "2885-2": ["Gesamteiweiß", "Leber"],
  "1751-7": ["Albumin", "Leber"],
  "10834-0": ["Globulin", "Leber"],
  "1975-2": ["Bilirubin gesamt", "Leber"],
  "6768-6": ["Alkalische Phosphatase", "Leber"],
  "1742-6": ["ALT (GPT)", "Leber"],
  "1920-8": ["AST (GOT)", "Leber"],
  "6301-6": ["INR", "Gerinnung"],
  "5902-2": ["Prothrombinzeit", "Gerinnung"],
  "5811-5": ["Spez. Gewicht (Urin)", "Urin"],
  "5803-2": ["pH (Urin)", "Urin"],
  "5792-7": ["Glukose (Urin)", "Urin"],
  "5804-0": ["Protein (Urin)", "Urin"],
  "20505-4": ["Bilirubin (Urin)", "Urin"],
  "5797-6": ["Ketone (Urin)", "Urin"],
  "5821-4": ["Leukozyten (Urinsediment)", "Urin"],
  "13945-1": ["Erythrozyten (Urinsediment)", "Urin"],
  "5787-7": ["Epithelzellen (Urinsediment)", "Urin"],
};

export function labName(series: Pick<ObservationSeries, "code" | "display">): string {
  return LABS[series.code.code ?? ""]?.[0] ?? series.display;
}

// German names of the laboratory panels (DiagnosticReport codes) Synthea produces.
const REPORT_NAMES: Record<string, string> = {
  "51990-0": "Elektrolyte, Niere, Glukose (Basis-Stoffwechselprofil)",
  "24323-8": "Erweitertes Stoffwechselprofil (mit Leberwerten)",
  "58410-2": "Kleines Blutbild",
  "57023-4": "Differentialblutbild",
  "57698-3": "Lipidprofil (Blutfette)",
  "75689-0": "Eisenstatus",
  "89577-1": "Troponin I (hochsensitiv)",
  "34528-0": "Gerinnung (Quick/INR)",
  "24357-6": "Urinstatus (Teststreifen)",
  "94531-1": "SARS-CoV-2-PCR",
  "92143-7": "Atemwegserreger (PCR-Panel)",
  "80381-7": "Influenza A/B (Schnelltest)",
  "600-7": "Blutkultur",
};

export function reportName(report: { code: { code: string | null }; display: string }): string {
  return REPORT_NAMES[report.code.code ?? ""] ?? report.display;
}

export function labGroup(series: ObservationSeries): LabGroup {
  return LABS[series.code.code ?? ""]?.[1] ?? "Weitere";
}

// --- Vital signs -----------------------------------------------------------

export const VITAL = {
  systolic: "8480-6",
  diastolic: "8462-4",
  heartRate: "8867-4",
  respiratoryRate: "9279-1",
  temperature: "8310-5",
  oxygenSaturation: "2708-6",
  weight: "29463-7",
  height: "8302-2",
  bmi: "39156-5",
  pain: "72514-3",
} as const;

const VITAL_NAMES: Record<string, [string, string]> = {
  [VITAL.systolic]: ["Systolisch", "RR sys"],
  [VITAL.diastolic]: ["Diastolisch", "RR dia"],
  [VITAL.heartRate]: ["Herzfrequenz", "HF"],
  [VITAL.respiratoryRate]: ["Atemfrequenz", "AF"],
  [VITAL.temperature]: ["Körpertemperatur", "Temp"],
  [VITAL.oxygenSaturation]: ["Sauerstoffsättigung", "SpO₂"],
  "59408-5": ["Sauerstoffsättigung", "SpO₂"],
  [VITAL.weight]: ["Körpergewicht", "Gewicht"],
  [VITAL.height]: ["Körpergröße", "Größe"],
  [VITAL.bmi]: ["Body-Mass-Index", "BMI"],
  [VITAL.pain]: ["Schmerzstärke (NRS)", "Schmerz"],
};

export function vitalName(series: ObservationSeries): string {
  return VITAL_NAMES[series.code.code ?? ""]?.[0] ?? series.display;
}

export function vitalShortName(series: ObservationSeries): string {
  return VITAL_NAMES[series.code.code ?? ""]?.[1] ?? series.display;
}

export function findSeries(series: ObservationSeries[], loinc: string): ObservationSeries | undefined {
  return series.find((s) => s.code.code === loinc);
}
