// Who may document what. The backend decides (backend/app/auth.py) and
// reports it per user in GET /me; the frontend only hides what the backend
// would refuse. A plain module, usable from server and client components.

import type { StatusKind } from "@/app/actions";

export type Area =
  | "patients"
  | "encounters"
  | "vitals"
  | "allergies"
  | "notes"
  | "labs"
  | "conditions"
  | "medications"
  | "careplans"
  | "explanations"
  | "ecg-analyses";

export type Me = {
  username: string;
  name: string;
  roles: string[];
  role_label: string;
  practitioner_id: string;
  may_write: Partial<Record<Area, boolean>>;
};

/** As in "darf keine … dokumentieren" (mirrors the backend's messages). */
export const AREA_LABELS: Record<Area, string> = {
  patients: "Stammdaten",
  encounters: "Besuche",
  vitals: "Vitalwerte",
  allergies: "Allergien",
  notes: "Notizen",
  labs: "Laborwerte",
  conditions: "Diagnosen",
  medications: "Verordnungen",
  careplans: "Behandlungspläne",
  explanations: "Patientenerklärungen",
  "ecg-analyses": "EKG-Analysen",
};

export function mayWrite(me: Me, area: Area): boolean {
  return me.may_write[area] === true;
}

/** The area a status change belongs to (observations: vital signs unless told otherwise). */
export function areaOfStatusKind(kind: StatusKind, observationArea: "vitals" | "labs" = "vitals"): Area {
  return kind === "observations" ? observationArea : kind;
}
