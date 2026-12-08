import { notFound } from "next/navigation";
import { Suspense } from "react";

import { MyName, RequireWrite } from "@/components/auth/MeProvider";
import { DocumentationForm } from "@/components/forms/DocumentationForm";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { Panel } from "@/components/ui";
import { getConditions, getEncounters } from "@/lib/api";
import { DOC_META, isDocKind } from "@/lib/documentation";
import { isNonDisease } from "@/lib/grouping";
import { orNotFound } from "@/lib/load";

export default function DocumentPage({ params }: PageProps<"/patients/[id]/document/[kind]">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Document params={params} />
    </Suspense>
  );
}

async function Document({ params }: Pick<PageProps<"/patients/[id]/document/[kind]">, "params">) {
  const { id, kind } = await params;
  if (!isDocKind(kind)) notFound();
  // Visits and active diagnoses feed the form's selects (encounter, indication).
  const [encounters, conditions] = await orNotFound(Promise.all([getEncounters(id), getConditions(id)]));
  const activeConditions = conditions.filter((c) => c.clinical_status === "active" && !isNonDisease(c));

  return (
    <div className="mx-auto max-w-3xl">
      <Panel title={DOC_META[kind].title} meta={<>Erfasser: <MyName withRole /></>}>
        <RequireWrite area={DOC_META[kind].endpoint}>
          <DocumentationForm kind={kind} patientId={id} context={{ encounters, conditions: activeConditions }} />
        </RequireWrite>
      </Panel>
    </div>
  );
}
