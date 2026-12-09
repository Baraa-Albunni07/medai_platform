import "server-only";

import { redirect } from "next/navigation";
import { cache } from "react";

import { readSession } from "@/lib/auth/server";
import type { Me } from "@/lib/permissions";

// Typed client for the MedAI backend (backend/app/models.py mirrors these types).
// Runs on the server only: the browser never talks to the backend or FHIR directly.
// Every request carries the logged-in user's access token from the session.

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
  language_code: string | null;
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

export type CarePlan = {
  id: string;
  title: string;
  description: string | null;
  status: string | null;
  start: string | null;
  end: string | null;
  author: string | null;
  activities: { code: Coding; display: string; status: string | null }[];
  addresses: string[];
};

export type Note = {
  id: string;
  title: string;
  type: string | null;
  status: string | null;
  date: string | null;
  author: string | null;
  encounter_id: string | null;
  text: string | null;
};

export type ImagingSeries = {
  uid: string | null;
  modality: string | null;
  description: string | null;
  instances: number | null;
  body_site: string | null;
};

export type ImagingStudy = {
  id: string;
  study_uid: string | null;
  status: string | null;
  started: string | null;
  description: string | null;
  modalities: string[];
  number_of_series: number | null;
  number_of_instances: number | null;
  location: string | null;
  note: string | null;
  /** Images are in the MedAI archive and can be opened in the viewer. */
  viewable: boolean;
  series: ImagingSeries[];
};

export type CatalogItem = {
  system: string;
  code: string;
  display: string;
  count: number;
  unit: string | null;
};

export class NotFoundError extends Error {}

async function authorization(): Promise<Record<string, string>> {
  const session = await readSession();
  return session ? { Authorization: `Bearer ${session.accessToken}` } : {};
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${BACKEND_URL}${path}`, {
    headers: { Accept: "application/json", ...(await authorization()) },
  });
  // Session no longer accepted (e.g. Keycloak restarted): log in again.
  if (response.status === 401) redirect("/login?error=expired");
  if (response.status === 404) throw new NotFoundError(path);
  if (!response.ok) throw new Error(`Backend returned ${response.status} for ${path}`);
  return response.json() as Promise<T>;
}

const id = (patientId: string) => encodeURIComponent(patientId);

export function searchPatients(query: {
  name?: string;
  birthdate?: string;
  identifier?: string;
  page?: number;
  pageSize?: number;
}) {
  const params = new URLSearchParams();
  if (query.name) params.set("name", query.name);
  if (query.birthdate) params.set("birthdate", query.birthdate);
  if (query.identifier) params.set("identifier", query.identifier);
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

export const getCarePlans = (patientId: string) =>
  get<CarePlan[]>(`/patients/${id(patientId)}/careplans`);

export const getNotes = (patientId: string) => get<Note[]>(`/patients/${id(patientId)}/notes`);

export type ReportResult = {
  observation_id: string;
  code: Coding;
  display: string;
  value: number | null;
  /** Non-numeric results, e.g. "Not detected". */
  value_text: string | null;
  unit: string | null;
};

export type Report = {
  id: string;
  code: Coding;
  display: string;
  category: string | null;
  status: string | null;
  effective: string | null;
  issued: string | null;
  performer: string | null;
  results: ReportResult[];
};

/** Laboratory reports with their results, newest first. */
export const getReports = (patientId: string) => get<Report[]>(`/patients/${id(patientId)}/reports`);

export type ExplanationFact = {
  id: string;
  source: string;
  /** In the explanation's language; nameDe in German. */
  name: string;
  name_de: string | null;
  value: string;
  reference_range: string | null;
  flag: "low" | "normal" | "high" | "none";
  flag_text: string;
};

export type ExplanationSentence = {
  text: string;
  /** The checked German sentence it was translated from. */
  text_de: string | null;
  /** Fact ids (F1, ...) the sentence relies on; empty for the fixed sentences. */
  facts: string[];
  origin: "model" | "system";
};

/** P1: a plain-language explanation of a report for the patient. */
export type Explanation = {
  id: string;
  report_id: string | null;
  title: string;
  status: "preliminary" | "final";
  created: string | null;
  model: string | null;
  model_version: string | null;
  requested_by: string | null;
  released_by: string | null;
  released_at: string | null;
  language: string | null;
  title_de: string | null;
  reference_source: string | null;
  facts: ExplanationFact[];
  sentences: ExplanationSentence[];
  removed_sentences: number;
};

export const getExplanations = (patientId: string) =>
  get<Explanation[]>(`/patients/${id(patientId)}/explanations`);

/** The newest explanations of all patients (P1 overview page). */
export const getRecentExplanations = () =>
  get<(Explanation & { patient: PatientSummary | null })[]>("/explainer/explanations");

export type ExplainerStatus = {
  status: "ready" | "model-unavailable" | "unreachable";
  model: string | null;
  model_version: string | null;
  detail: string | null;
};

export const getExplainerStatus = () => get<ExplainerStatus>("/explainer/status");

export const getImaging = (patientId: string) =>
  get<ImagingStudy[]>(`/patients/${id(patientId)}/imaging`);

export type ArchivedStudy = ImagingStudy & { patient: PatientSummary | null };

/** All studies with images in the archive, each with its patient. */
export const getArchive = () => get<ArchivedStudy[]>("/imaging/studies");

export type Worklist = {
  patients_total: number;
  patients_registered: number;
  open_encounters_total: number;
  archived_studies: number;
  open_encounters: (Encounter & { patient: PatientSummary | null })[];
};

export const getWorklist = () => get<Worklist>("/worklist");

/** The logged-in user and what their role may document (once per request). */
export const getMe = cache(() => get<Me>("/me"));

export function searchCatalog(name: string, q: string, limit = 15) {
  const params = new URLSearchParams({ q, limit: String(limit) });
  return get<CatalogItem[]>(`/catalog/${encodeURIComponent(name)}?${params}`);
}

// --- writes ------------------------------------------------------------------

/** Validation problem from the backend: FastAPI/Pydantic error list or a message. */
export type BackendError = {
  status: number;
  detail:
    | string
    | { loc: (string | number)[]; msg: string; type: string; ctx?: Record<string, unknown> }[]
    /** P1: an explanation that failed the module's checks. */
    | { message: string; problems: string[] };
};

export type WriteResult<T> = { ok: true; data: T } | { ok: false; error: BackendError };

export async function send<T>(method: "POST" | "PUT" | "PATCH", path: string, body: unknown): Promise<WriteResult<T>> {
  const response = await fetch(`${BACKEND_URL}${path}`, {
    method,
    headers: { "Content-Type": "application/json", Accept: "application/json", ...(await authorization()) },
    body: JSON.stringify(body),
  });
  if (response.status === 401) {
    return { ok: false, error: { status: 401, detail: "Sitzung abgelaufen. Bitte neu anmelden." } };
  }
  const payload = await response.json().catch(() => ({ detail: response.statusText }));
  if (response.ok) return { ok: true, data: payload as T };
  return { ok: false, error: { status: response.status, detail: payload.detail ?? response.statusText } };
}

// --- ECG (K1) -----------------------------------------------------------------

export type EcgFinding = { code: string; display: string };

/** A 12-lead ECG with its written report, without the samples. */
export type Ecg = {
  id: string;
  recorded: string | null;
  report_id: string | null;
  conclusion: string | null;
  performer: string | null;
  findings: EcgFinding[];
  note: string | null;
  source_id: string | null;
};

export type EcgLead = { name: string; samples: number[] };

/** value in mV = origin + sample * factor */
export type EcgDetail = Ecg & {
  sampling_rate: number;
  origin: number;
  factor: number;
  leads: EcgLead[];
};

export const getEcgs = (patientId: string) => get<Ecg[]>(`/patients/${id(patientId)}/ecgs`);

export const getEcg = (patientId: string, ecgId: string) =>
  get<EcgDetail>(`/patients/${id(patientId)}/ecgs/${id(ecgId)}`);

/** One of the six findings of the K1 model (Ribeiro et al. 2020). */
export type EcgAnalysisFinding = {
  code: string;
  label: string;
  snomed: string | null;
  probability: number;
  threshold: number;
  positive: boolean;
};

/** Measured by code from the R peaks, not by the model. */
export type EcgRhythm = {
  heart_rate: number | null;
  rr_variation: number | null;
  beats: number;
  r_peaks: number[];
  rr_ms: number[];
};

/** Occlusion analysis of one finding: probability drop per lead and per lead and second. */
export type EcgEvidence = {
  code: string;
  leads: { lead: string; drop: number }[];
  segment_seconds: number;
  segments: number[][]; // same lead order as `leads`
};

/** An AI analysis of an ECG, preliminary until a doctor releases it. */
export type EcgAnalysis = {
  id: string;
  ecg_id: string | null;
  status: "preliminary" | "final" | string;
  created: string | null;
  conclusion: string | null;
  model: string | null;
  model_version: string | null;
  model_citation: string | null;
  model_weights: string | null;
  requested_by: string | null;
  released_by: string | null;
  released_at: string | null;
  findings: EcgAnalysisFinding[];
  rhythm: EcgRhythm | null;
  hints: string[];
  evidence: EcgEvidence[];
};

export const getEcgAnalyses = (patientId: string, ecgId: string) =>
  get<EcgAnalysis[]>(`/patients/${id(patientId)}/ecgs/${id(ecgId)}/analyses`);

/** The 50 newest AI ECG analyses of all patients, each with its patient. */
export const getRecentEcgAnalyses = () =>
  get<(EcgAnalysis & { patient: PatientSummary | null })[]>("/ecg-analysis/analyses");

/** A rate with its 95 % bootstrap interval (null if undefined). */
export type ValidationMetric = { value: number | null; low: number | null; high: number | null };

export type EcgValidationFinding = {
  code: string;
  label: string;
  threshold: number;
  positives: number;
  sensitivity: ValidationMetric;
  specificity: ValidationMetric;
  ppv: ValidationMetric;
  f1: ValidationMetric;
  auroc: ValidationMetric;
  f1_paper: number | null; // the model authors' own test set
};

/** External validation of the K1 model (module EVALUATION.md). */
export type EcgValidation = {
  date: string;
  dataset: string;
  folds: number[];
  analysed: number;
  findings: EcgValidationFinding[];
};

export type EcgModuleStatus = {
  status: "ready" | "model-unavailable" | "unreachable";
  model: string | null;
  model_version: string | null;
  detail: string | null;
  validation: EcgValidation | null;
};

export const getEcgModuleStatus = () => get<EcgModuleStatus>("/ecg-analysis/status");
