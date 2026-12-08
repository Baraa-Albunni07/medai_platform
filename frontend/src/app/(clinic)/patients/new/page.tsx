import type { Metadata } from "next";

import { RequireWrite } from "@/components/auth/MeProvider";
import { PatientForm } from "@/components/forms/PatientForm";
import { Panel } from "@/components/ui";

export const metadata: Metadata = { title: "Neuer Patient" };

export default function NewPatientPage() {
  return (
    <div className="mx-auto max-w-3xl p-4">
      <Panel title="Neuen Patienten anlegen" meta="Eine Patientennummer (MEDAI-…) wird automatisch vergeben">
        <RequireWrite area="patients">
          <PatientForm />
        </RequireWrite>
      </Panel>
    </div>
  );
}
