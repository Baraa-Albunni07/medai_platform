import type { Metadata } from "next";
import { Suspense } from "react";

import { ReportsView } from "@/components/patient/ReportsView";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { getExplanations, getReports } from "@/lib/api";
import { orNotFound } from "@/lib/load";

export const metadata: Metadata = { title: "Befunde" };

export default function ReportsPage({ params }: PageProps<"/patients/[id]/reports">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Reports params={params} />
    </Suspense>
  );
}

async function Reports({ params }: Pick<PageProps<"/patients/[id]/reports">, "params">) {
  const { id } = await params;
  const [reports, explanations] = await orNotFound(Promise.all([getReports(id), getExplanations(id)]));
  return <ReportsView patientId={id} reports={reports} explanations={explanations} />;
}
