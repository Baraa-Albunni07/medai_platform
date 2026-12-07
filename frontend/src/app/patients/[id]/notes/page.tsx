import { Suspense } from "react";

import { NotesView } from "@/components/patient/NotesView";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { getNotes } from "@/lib/api";
import { orNotFound } from "@/lib/load";

export default function NotesPage({ params }: PageProps<"/patients/[id]/notes">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Notes params={params} />
    </Suspense>
  );
}

async function Notes({ params }: Pick<PageProps<"/patients/[id]/notes">, "params">) {
  const { id } = await params;
  const notes = await orNotFound(getNotes(id));
  return <NotesView notes={notes} patientId={id} />;
}
