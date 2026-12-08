import { Suspense } from "react";

import { RequireWrite } from "@/components/auth/MeProvider";
import { PatientForm } from "@/components/forms/PatientForm";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { Panel } from "@/components/ui";
import { getPatient } from "@/lib/api";
import { orNotFound } from "@/lib/load";

export default function EditPatientPage({ params }: PageProps<"/patients/[id]/edit">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Edit params={params} />
    </Suspense>
  );
}

async function Edit({ params }: Pick<PageProps<"/patients/[id]/edit">, "params">) {
  const { id } = await params;
  const patient = await orNotFound(getPatient(id));
  return (
    <div className="mx-auto max-w-3xl">
      <Panel title="Stammdaten bearbeiten" meta={`PID ${patient.mrn ?? patient.id}`}>
        <RequireWrite area="patients">
          <PatientForm patient={patient} />
        </RequireWrite>
      </Panel>
    </div>
  );
}
