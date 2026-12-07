import "server-only";

// Typed client for the MedAI backend (backend/app/models.py mirrors these types).
// Runs on the server only: the browser never talks to the backend or FHIR directly.

const BACKEND_URL = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export type Coding = { system: string | null; code: string | null; display: string | null };

export type PatientSummary = {
  id: string;
  name: string;
  given: string[];
  family: string | null;
  gender: string | null;
  birth_date: string | null;
  age: number | null;
  deceased: boolean;
  mrn: string | null;
};

export type PatientDetail = PatientSummary & {
  phone: string | null;
  address: {
    line: string[];
    city: string | null;
    state: string | null;
    postal_code: string | null;
    country: string | null;
  } | null;
  marital_status: string | null;
  language: string | null;
};

export type PatientPage = {
  items: PatientSummary[];
  total: number;
  page: number;
  page_size: number;
};

export type Condition = {
  id: string;
  code: Coding;
  display: string;
  kind: string | null;
  clinical_status: string | null;
  verification_status: string | null;
  onset: string | null;
  abatement: string | null;
};

export type SeriesValue = { observation_id: string; date: string; value: number };

/** Numeric time series of one LOINC code (lab result or vital sign), oldest first. */
export type ObservationSeries = {
  code: Coding;
  display: string;
  unit: string | null;
  values: SeriesValue[];
  latest: SeriesValue;
};

export type Medication = {
  id: string;
  code: Coding;
  display: string;
  status: string | null;
  authored_on: string | null;
  requester: string | null;
  reason: string | null;
  dosage: string | null;
};

export type Allergy = {
  id: string;
  code: Coding;
  display: string;
  type: string | null;
  categories: string[];
  criticality: string | null;
  clinical_status: string | null;
  verification_status: string | null;
  recorded: string | null;
  reactions: string[];
  severity: string | null;
};

export type Encounter = {
  id: string;
  class_code: string | null;
  type: string | null;
  reason: string | null;
  status: string | null;
  start: string | null;
  end: string | null;
  practitioner: string | null;
  location: string | null;
};

export class NotFoundError extends Error {}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${BACKEND_URL}${path}`, {
    headers: { Accept: "application/json" },
  });
  if (response.status === 404) throw new NotFoundError(path);
  if (!response.ok) throw new Error(`Backend returned ${response.status} for ${path}`);
  return response.json() as Promise<T>;
}

const id = (patientId: string) => encodeURIComponent(patientId);

export function searchPatients(query: { name?: string; page?: number; pageSize?: number }) {
  const params = new URLSearchParams();
  if (query.name) params.set("name", query.name);
  params.set("page", String(query.page ?? 1));
  params.set("page_size", String(query.pageSize ?? 20));
  return get<PatientPage>(`/patients?${params}`);
}

export const getPatient = (patientId: string) => get<PatientDetail>(`/patients/${id(patientId)}`);

export const getConditions = (patientId: string) =>
  get<Condition[]>(`/patients/${id(patientId)}/conditions`);

export const getLabs = (patientId: string) =>
  get<ObservationSeries[]>(`/patients/${id(patientId)}/labs`);

export const getVitals = (patientId: string) =>
  get<ObservationSeries[]>(`/patients/${id(patientId)}/vitals`);

export const getAllergies = (patientId: string) =>
  get<Allergy[]>(`/patients/${id(patientId)}/allergies`);

export const getEncounters = (patientId: string) =>
  get<Encounter[]>(`/patients/${id(patientId)}/encounters`);

export const getMedications = (patientId: string) =>
  get<Medication[]>(`/patients/${id(patientId)}/medications`);
