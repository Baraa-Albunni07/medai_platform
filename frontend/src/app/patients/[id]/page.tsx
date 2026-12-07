import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ConditionList } from "@/components/ConditionList";
import { LabPanel } from "@/components/LabPanel";
import { MedicationList } from "@/components/MedicationList";
import {
  getConditions,
  getLabs,
  getMedications,
  getPatient,
  NotFoundError,
  type PatientDetail,
} from "@/lib/api";
import { capitalize, formatDate } from "@/lib/format";

export default function PatientPage({ params }: PageProps<"/patients/[id]">) {
  return (
    <div className="space-y-4">
      <Link href="/patients" className="text-ink-muted hover:text-ink text-sm">
        ← All patients
      </Link>
      <Suspense fallback={<RecordSkeleton />}>
        <PatientRecord params={params} />
      </Suspense>
    </div>
  );
}

async function PatientRecord({ params }: Pick<PageProps<"/patients/[id]">, "params">) {
  const { id } = await params;
  // All four requests run in parallel.
  const [patient, conditions, labs, medications] = await Promise.all([
    getPatient(id),
    getConditions(id),
    getLabs(id),
    getMedications(id),
  ]).catch((error: unknown) => {
    if (error instanceof NotFoundError) notFound();
    throw error;
  });

  return (
    <>
      <title>{`${patient.name} · MedAI`}</title>
      <PatientHeader patient={patient} />
      <div className="grid gap-4 lg:grid-cols-3">
        <section className="lg:col-span-2">
          <LabPanel series={labs} />
        </section>
        <div className="space-y-4">
          <ConditionList conditions={conditions} />
          <MedicationList medications={medications} />
        </div>
      </div>
    </>
  );
}

function PatientHeader({ patient }: { patient: PatientDetail }) {
  const address = patient.address
    ? [patient.address.line.join(", "), patient.address.city, patient.address.state]
        .filter(Boolean)
        .join(", ")
    : null;
  const facts: [string, string | null][] = [
    ["Gender", capitalize(patient.gender)],
    ["Age", patient.age !== null ? `${patient.age} years` : null],
    ["Date of birth", formatDate(patient.birth_date)],
    ["MRN", patient.mrn ? patient.mrn.slice(0, 8) : null],
    ["Phone", patient.phone],
    ["Language", patient.language],
    ["Marital status", patient.marital_status],
    ["Address", address],
  ];
  return (
    <header className="border-line bg-surface rounded-lg border p-5">
      <h1 className="text-2xl font-semibold tracking-tight">
        {patient.name}
        {patient.deceased && <span className="text-ink-muted ml-2 text-base font-normal">(deceased)</span>}
      </h1>
      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt className="text-ink-muted text-xs">{label}</dt>
            <dd className="tabular">{value ?? "—"}</dd>
          </div>
        ))}
      </dl>
    </header>
  );
}

function RecordSkeleton() {
  const block = "border-line bg-surface animate-pulse rounded-lg border";
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading patient record">
      <div className={`${block} h-32`} />
      <div className="grid gap-4 lg:grid-cols-3">
        <div className={`${block} h-96 lg:col-span-2`} />
        <div className={`${block} h-96`} />
      </div>
    </div>
  );
}
