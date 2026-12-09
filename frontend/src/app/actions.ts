"use server";

// Server Actions: the forms post here, these call the backend. The browser
// never talks to the backend or the FHIR server directly.

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { type PatientDetail, send } from "@/lib/api";
import { DOC_META, type DocKind, isDocKind, patientPayload, payloadFor } from "@/lib/documentation";
import { type FormState, toFormState, values } from "@/lib/forms";

const ID_PATTERN = /^[A-Za-z0-9\-.]{1,64}$/;

function assertId(id: string): string {
  if (!ID_PATTERN.test(id)) throw new Error("Invalid id");
  return encodeURIComponent(id);
}

/** Create (patientId null) or update a patient, then open the record. */
export async function savePatient(patientId: string | null, _prev: FormState, form: FormData): Promise<FormState> {
  const body = patientPayload(form);
  const result = patientId
    ? await send<PatientDetail>("PUT", `/patients/${assertId(patientId)}`, body)
    : await send<PatientDetail>("POST", "/patients", body);
  if (!result.ok) return toFormState(result.error, values(form));
  redirect(`/patients/${encodeURIComponent(result.data.id)}`);
}

/** Save a documentation form, then show the record view it belongs to. */
export async function saveDocumentation(
  kind: DocKind,
  patientId: string,
  _prev: FormState,
  form: FormData,
): Promise<FormState> {
  if (!isDocKind(kind)) throw new Error("Unknown documentation kind");
  const { endpoint, tab } = DOC_META[kind];
  const result = await send("POST", `/patients/${assertId(patientId)}/${endpoint}`, payloadFor(kind, form));
  if (!result.ok) return toFormState(result.error, values(form));
  redirect(`/patients/${encodeURIComponent(patientId)}${tab}`);
}

export type StatusKind = "conditions" | "allergies" | "medications" | "encounters" | "careplans" | "notes" | "observations";

/** Change the status of one or more entries (e.g. all active orders of a drug). */
export async function changeStatus(
  patientId: string,
  kind: StatusKind,
  ids: string[],
  status: string,
): Promise<{ error?: string }> {
  for (const id of ids) {
    const result = await send("PATCH", `/patients/${assertId(patientId)}/${kind}/${assertId(id)}`, { status });
    if (!result.ok) {
      const detail = result.error.detail;
      return { error: typeof detail === "string" ? detail : "Status konnte nicht geändert werden." };
    }
  }
  refresh();
  return {};
}

// --- P1: explanations of reports for patients ------------------------------------

export type ExplainResult = { error?: string; problems?: string[] };

function explainError(detail: unknown, status: number): ExplainResult {
  if (detail && typeof detail === "object" && !Array.isArray(detail) && "problems" in detail) {
    const { message, problems } = detail as { message: string; problems: string[] };
    return { error: message, problems };
  }
  if (typeof detail === "string") return { error: detail };
  return { error: status === 503 ? "Der Befund-Erklärer ist nicht verfügbar." : "Die Erklärung konnte nicht erstellt werden." };
}

/** Ask P1 for a checked explanation of a report (stored as preliminary). */
export async function explainReport(patientId: string, reportId: string, language = "de"): Promise<ExplainResult> {
  if (!["de", "en", "tr", "ar", "uk"].includes(language)) throw new Error("Unknown language");
  const result = await send("POST", `/patients/${assertId(patientId)}/reports/${assertId(reportId)}/explanations`, { language });
  if (!result.ok) return explainError(result.error.detail, result.error.status);
  refresh();
  return {};
}

/** Release (doctor checked it) or discard an explanation. */
export async function decideExplanation(
  patientId: string,
  explanationId: string,
  decision: "release" | "discard",
): Promise<ExplainResult> {
  const path = `/patients/${assertId(patientId)}/explanations/${assertId(explanationId)}/${decision}`;
  const result = await send("POST", path, {});
  if (!result.ok) return explainError(result.error.detail, result.error.status);
  refresh();
  return {};
}

// --- K1: AI analysis of ECGs ------------------------------------------------------

export type EcgAnalysisResult = { error?: string };

function analysisError(detail: unknown, status: number): EcgAnalysisResult {
  if (typeof detail === "string") return { error: detail };
  return { error: status === 503 ? "Die EKG-Analyse ist nicht verfügbar." : "Die EKG-Analyse ist fehlgeschlagen." };
}

/** Ask K1 to analyse an ECG (stored as a preliminary report). */
export async function analyseEcg(patientId: string, ecgId: string): Promise<EcgAnalysisResult> {
  const result = await send("POST", `/patients/${assertId(patientId)}/ecgs/${assertId(ecgId)}/analyses`, {});
  if (!result.ok) return analysisError(result.error.detail, result.error.status);
  refresh();
  return {};
}

/** Release (doctor checked it) or discard an ECG analysis. */
export async function decideEcgAnalysis(
  patientId: string,
  analysisId: string,
  decision: "release" | "discard",
): Promise<EcgAnalysisResult> {
  const path = `/patients/${assertId(patientId)}/ecg-analyses/${assertId(analysisId)}/${decision}`;
  const result = await send("POST", path, {});
  if (!result.ok) return analysisError(result.error.detail, result.error.status);
  refresh();
  return {};
}
