import Link from "next/link";
import { notFound } from "next/navigation";

import { AlertIcon, PrinterIcon } from "@/components/icons";
import { DocumentMenu } from "@/components/patient/DocumentMenu";
import { PatientTabs } from "@/components/patient/PatientTabs";
import { RememberPatient } from "@/components/patient/RememberPatient";
import { getAllergies, getConditions, getEncounters, getPatient, NotFoundError } from "@/lib/api";
import { formatDate, formatPatientName, shortId, withoutSemanticTag } from "@/lib/format";
import { isNonDisease } from "@/lib/grouping";
import { printPageMargins } from "@/lib/print";
import { genderLabel } from "@/lib/labels";
import { Can } from "@/components/auth/MeProvider";

/**
 * Patient banner, always visible while the record is open: identity, allergies
 * and active problems. Allergies get the strongest visual weight, as in
 * clinical systems, because they matter for every order.
 */
export async function PatientBanner({ patientId }: { patientId: string }) {
  const [patient, allergies, conditions, encounters] = await Promise.all([
    getPatient(patientId),
    getAllergies(patientId),
    getConditions(patientId),
    getEncounters(patientId),
  ]).catch((error: unknown) => {
    if (error instanceof NotFoundError) notFound();
    throw error;
  });

  const activeAllergies = allergies.filter((a) => a.clinical_status !== "resolved" && a.clinical_status !== "inactive");
  const activeProblems = [
    ...new Set(
      conditions
        .filter((c) => c.clinical_status === "active" && !isNonDisease(c))
        .map((c) => withoutSemanticTag(c.display)),
    ),
  ];
  const lastVisit = encounters[0]?.start ?? null;
  const name = formatPatientName(patient.family, patient.given, patient.name);
  const initials = `${patient.family?.[0] ?? ""}${patient.given[0]?.[0] ?? ""}`;

  const facts = [
    genderLabel(patient.gender),
    patient.age !== null ? `${patient.age} J.` : null,
    `geb. ${formatDate(patient.birth_date)}`,
    `PID ${shortId(patient.mrn ?? patient.id)}`,
  ].filter(Boolean);

  return (
    <>
    {/* Every printed page names the patient and its page number (CSS page
        margin boxes, repeated by the browser on each page). */}
    <style>{printPageMargins(`${name} · geb. ${formatDate(patient.birth_date)} · PID ${shortId(patient.mrn ?? patient.id)}`)}</style>
    {/* Printed pages must always identify the patient (the banner is screen-only). */}
    <div className="patient-print-header mb-3 hidden border-b-2 border-black pb-1 text-[12px] print:block">
      <strong className="text-[14px]">{name}</strong> · geb. {formatDate(patient.birth_date)} ·{" "}
      {genderLabel(patient.gender)} · PID {shortId(patient.mrn ?? patient.id)}
      {activeAllergies.length > 0 && (
        <> · ⚠ Allergien: {activeAllergies.map((a) => withoutSemanticTag(a.display)).join(", ")}</>
      )}
    </div>
    <div className="border-line bg-surface sticky top-0 z-10 border-b shadow-[0_1px_2px_rgba(0,0,0,0.04)] print:hidden">
      <title>{`${name} · MedAI`}</title>
      <RememberPatient patient={{ id: patientId, name, birthDate: patient.birth_date, gender: patient.gender }} />
      <div className="flex flex-wrap items-start gap-x-6 gap-y-2 px-4 pb-2 pt-3">
        <div className="flex items-center gap-3">
          <div className="bg-accent-soft text-accent grid size-10 place-items-center rounded-full text-[14px] font-semibold">
            {initials}
          </div>
          <div>
            <h1 className="text-[17px] font-semibold leading-tight tracking-tight">
              {name}
              {patient.deceased && <span className="text-ink-3 ml-2 text-[13px] font-normal">† verstorben</span>}
            </h1>
            <p className="text-ink-2 tabular text-[12.5px]">{facts.join(" · ")}</p>
          </div>
        </div>

        <dl className="text-ink-2 ml-auto grid grid-cols-[auto_auto] gap-x-3 text-[12px]">
          <dt className="text-ink-3">Letzter Besuch</dt>
          <dd className="tabular">{formatDate(lastVisit)}</dd>
          <dt className="text-ink-3">Besuche</dt>
          <dd className="tabular">{encounters.length}</dd>
        </dl>
        <div className="flex items-center gap-2">
          <Link
            href={`/patients/${patientId}/print`}
            className="border-line-strong text-ink-2 hover:bg-surface-2 flex items-center gap-1.5 rounded-md border px-3 py-1.5"
          >
            <PrinterIcon className="size-4" />
            Drucken
          </Link>
          <Can area="patients">
            <Link
              href={`/patients/${patientId}/edit`}
              className="border-line-strong text-ink-2 hover:bg-surface-2 rounded-md border px-3 py-1.5"
            >
              Stammdaten
            </Link>
          </Can>
          <DocumentMenu patientId={patientId} />
        </div>
      </div>

      <div className="flex flex-wrap gap-2 px-4 pb-2.5 text-[12px]">
        {activeAllergies.length > 0 ? (
          <div className="border-critical/30 bg-critical-soft text-critical flex max-w-full items-center gap-1.5 rounded border px-2 py-1">
            <AlertIcon className="size-3.5 shrink-0" />
            <span className="font-semibold">Allergien ({activeAllergies.length}):</span>
            <span className="truncate">
              {activeAllergies.map((a) => withoutSemanticTag(a.display)).join(", ")}
            </span>
          </div>
        ) : (
          <div className="border-line bg-surface-2 text-ink-2 rounded border px-2 py-1">
            Keine bekannten Allergien
          </div>
        )}
        <div className="border-line bg-surface-2 text-ink-2 flex max-w-full items-center gap-1.5 rounded border px-2 py-1">
          <span className="font-semibold">Aktive Diagnosen ({activeProblems.length}):</span>
          <span className="truncate">{activeProblems.length ? activeProblems.join(", ") : "keine"}</span>
        </div>
      </div>

      <PatientTabs patientId={patientId} />
    </div>
    </>
  );
}

export function PatientBannerSkeleton() {
  return (
    <div className="border-line bg-surface border-b px-4 py-3" aria-busy="true" aria-label="Patient wird geladen">
      <div className="flex items-center gap-3">
        <div className="bg-line size-10 animate-pulse rounded-full" />
        <div className="space-y-1.5">
          <div className="bg-line h-4 w-56 animate-pulse rounded" />
          <div className="bg-line h-3 w-72 animate-pulse rounded" />
        </div>
      </div>
      <div className="bg-line mt-3 h-6 w-[60%] animate-pulse rounded" />
      <div className="bg-line mt-3 h-6 w-96 animate-pulse rounded" />
    </div>
  );
}
