// German labels for FHIR codes. Clinical terms from the data itself (SNOMED,
// RxNorm displays) stay in English: translating them would need a licensed
// terminology mapping, not a lookup table.

const lookup = (table: Record<string, string>) => (code: string | null | undefined) =>
  code ? (table[code] ?? code) : "—";

export const genderLabel = lookup({
  male: "männlich",
  female: "weiblich",
  other: "divers",
  unknown: "unbekannt",
});

export const genderShort = lookup({ male: "m", female: "w", other: "d", unknown: "?" });

export const conditionStatusLabel = lookup({
  active: "aktiv",
  recurrence: "Rezidiv",
  relapse: "Rückfall",
  inactive: "inaktiv",
  remission: "Remission",
  resolved: "abgeklungen",
});

export const conditionKindLabel = lookup({
  disorder: "Erkrankung",
  finding: "Befund",
  situation: "Situation",
  "morphologic abnormality": "Morphologie",
});

export const medicationStatusLabel = lookup({
  active: "aktiv",
  "on-hold": "pausiert",
  cancelled: "storniert",
  completed: "abgeschlossen",
  stopped: "abgesetzt",
  "entered-in-error": "fehlerhaft",
  draft: "Entwurf",
});

export const allergyCategoryLabel = lookup({
  food: "Nahrungsmittel",
  medication: "Medikament",
  environment: "Umwelt",
  biologic: "Biologisch",
});

export const criticalityLabel = lookup({
  low: "niedrig",
  high: "hoch",
  "unable-to-assess": "nicht beurteilbar",
});

export const severityLabel = lookup({ mild: "leicht", moderate: "mittel", severe: "schwer" });

// HL7 v3 ActCode encounter classes used by Synthea.
export const encounterClassLabel = lookup({
  AMB: "Ambulant",
  IMP: "Stationär",
  EMER: "Notfall",
  ACUTE: "Akut stationär",
  OBSENC: "Beobachtung",
  HH: "Hausbesuch",
  VR: "Telemedizin",
  SS: "Tagesklinik",
});

/** UCUM units as they are usually written in German clinical documents. */
export const unitLabel = (unit: string | null | undefined): string => {
  if (!unit) return "";
  const units: Record<string, string> = {
    "mm[Hg]": "mmHg",
    Cel: "°C",
    "kg/m2": "kg/m²",
    "{score}": "/10",
    "10*3/uL": "10³/µl",
    "10*6/uL": "10⁶/µl",
    "mL/min": "ml/min",
    "{nominal}": "",
    "{INR}": "",
    "/[HPF]": "/HPF",
  };
  return units[unit] ?? unit;
};
