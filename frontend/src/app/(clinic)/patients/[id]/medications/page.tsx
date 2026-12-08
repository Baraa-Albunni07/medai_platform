import Link from "next/link";
import { Suspense } from "react";

import { MedicationStatusBadge } from "@/components/patient/badges";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { StatusActions } from "@/components/patient/StatusActions";
import { Empty, Panel } from "@/components/ui";
import { getMedications } from "@/lib/api";
import { formatDate, withoutSemanticTag } from "@/lib/format";
import { groupByDrug } from "@/lib/grouping";
import { orNotFound } from "@/lib/load";
import { IN_ERROR } from "@/lib/statusActions";
import { Can } from "@/components/auth/MeProvider";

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
      action={
        <Can area="medications">
          <Link href={`/patients/${id}/document/medication`} className="text-accent text-[12px] font-medium hover:underline">
            + Verordnung
          </Link>
        </Can>
      }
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
              <th aria-label="Aktionen" />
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
                <td>
                  <StatusActions
                    patientId={id}
                    kind="medications"
                    ids={g.active ? g.activeIds : [g.latest.id]}
                    actions={g.active ? [{ status: "stopped", label: "Absetzen" }, IN_ERROR] : [IN_ERROR]}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
