import { Suspense } from "react";

import { ConditionsView } from "@/components/patient/ConditionsView";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { getConditions } from "@/lib/api";
import { orNotFound } from "@/lib/load";

export default function ConditionsPage({ params }: PageProps<"/patients/[id]/conditions">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Conditions params={params} />
    </Suspense>
  );
}

async function Conditions({ params }: Pick<PageProps<"/patients/[id]/conditions">, "params">) {
  const { id } = await params;
  const conditions = await orNotFound(getConditions(id));
  return <ConditionsView conditions={conditions} patientId={id} />;
}
