import { Suspense } from "react";

import { EncountersView } from "@/components/patient/EncountersView";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { getEncounters } from "@/lib/api";
import { orNotFound } from "@/lib/load";

export default function EncountersPage({ params }: PageProps<"/patients/[id]/encounters">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Encounters params={params} />
    </Suspense>
  );
}

async function Encounters({ params }: Pick<PageProps<"/patients/[id]/encounters">, "params">) {
  const { id } = await params;
  const encounters = await orNotFound(getEncounters(id));
  return <EncountersView encounters={encounters} patientId={id} />;
}
