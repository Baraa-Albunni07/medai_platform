import { Suspense } from "react";

import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { VitalsView } from "@/components/patient/VitalsView";
import { getVitals } from "@/lib/api";
import { orNotFound } from "@/lib/load";

export default function VitalsPage({ params }: PageProps<"/patients/[id]/vitals">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Vitals params={params} />
    </Suspense>
  );
}

async function Vitals({ params }: Pick<PageProps<"/patients/[id]/vitals">, "params">) {
  const { id } = await params;
  const vitals = await orNotFound(getVitals(id));
  return <VitalsView vitals={vitals} patientId={id} />;
}
