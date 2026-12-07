import { Suspense } from "react";

import { LabReport } from "@/components/patient/LabReport";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { getLabs } from "@/lib/api";
import { orNotFound } from "@/lib/load";

export default function LabsPage({ params }: PageProps<"/patients/[id]/labs">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Labs params={params} />
    </Suspense>
  );
}

async function Labs({ params }: Pick<PageProps<"/patients/[id]/labs">, "params">) {
  const { id } = await params;
  const labs = await orNotFound(getLabs(id));
  return <LabReport labs={labs} patientId={id} />;
}
