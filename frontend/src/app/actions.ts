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
