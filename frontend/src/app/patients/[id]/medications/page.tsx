import { Suspense } from "react";

import { MedicationStatusBadge } from "@/components/patient/badges";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { Empty, Panel } from "@/components/ui";
import { getMedications } from "@/lib/api";
import { formatDate, withoutSemanticTag } from "@/lib/format";
import { groupByDrug } from "@/lib/grouping";
import { orNotFound } from "@/lib/load";

export default function MedicationsPage({ params }: PageProps<"/patients/[id]/medications">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Medications params={params} />
    </Suspense>
  );
}

async function Medications({ params }: Pick<PageProps<"/patients/[id]/medications">, "params">) {
  const { id } = await params;
  const medications = await orNotFound(getMedications(id));
  // Active drugs first, then by most recent order.
  const groups = groupByDrug(medications).sort((a, b) => Number(b.active) - Number(a.active));
  const activeCount = groups.filter((g) => g.active).length;

  return (
    <Panel
      title="Medikation"
      meta={`${activeCount} aktiv · ${groups.length} Präparate · ${medications.length} Verordnungen`}
      flush
    >
      {groups.length === 0 ? (
        <Empty>Keine Verordnungen dokumentiert.</Empty>
      ) : (
        <table className="kis-table">
          <thead>
            <tr>
              <th>Präparat</th>
              <th>Status</th>
              <th>Indikation</th>
              <th>Erstverordnung</th>
              <th>Letzte Verordnung</th>
              <th className="text-right">Verordnungen</th>
              <th>Verordnet von</th>
            </tr>
          </thead>
          <tbody>
            {groups.map((g) => (
              <tr key={g.latest.id} className={g.active ? "" : "text-ink-2"}>
                <td>
                  <div className={g.active ? "font-medium" : ""}>{g.display}</div>
                  <div className="text-ink-3 font-mono text-[11.5px]">RxNorm {g.latest.code.code ?? "—"}</div>
                </td>
                <td>
                  <MedicationStatusBadge active={g.active} status={g.latest.status} />
                </td>
                <td>{g.latest.reason ? withoutSemanticTag(g.latest.reason) : "—"}</td>
                <td className="tabular whitespace-nowrap">{formatDate(g.firstOrdered)}</td>
                <td className="tabular whitespace-nowrap">{formatDate(g.latest.authored_on)}</td>
                <td className="tabular text-right">{g.orders}</td>
                <td className="whitespace-nowrap text-[12px]">{g.latest.requester ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
