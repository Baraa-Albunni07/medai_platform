import { Suspense } from "react";

import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { Badge, Empty, Panel } from "@/components/ui";
import { getImaging } from "@/lib/api";
import { formatDate, withoutSemanticTag } from "@/lib/format";
import { groupByDay, modalityName, viewerUrl } from "@/lib/imaging";
import { orNotFound } from "@/lib/load";

export default function ImagingPage({ params }: PageProps<"/patients/[id]/imaging">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Imaging params={params} />
    </Suspense>
  );
}

async function Imaging({ params }: Pick<PageProps<"/patients/[id]/imaging">, "params">) {
  const { id } = await params;
  const studies = await orNotFound(getImaging(id));
  // Browser-facing address of the OHIF viewer (read at request time).
  const viewerBase = process.env.VIEWER_URL ?? "http://localhost:3001";
  const visits = groupByDay(studies.filter((s) => s.viewable));
  const metadataOnly = studies.filter((s) => !s.viewable);

  return (
    <div className="space-y-3">
      <h2 className="text-[15px] font-semibold">
        Bildgebung <span className="text-ink-3 font-normal">({studies.length} Untersuchungen)</span>
      </h2>

      {visits.length === 0 && metadataOnly.length === 0 && (
        <Panel title="Bildgebung">
          <Empty>Keine Bildgebung dokumentiert.</Empty>
        </Panel>
      )}

      {visits.map((visit) => (
        <Panel
          key={visit.day}
          title={`${visit.modalities.map(modalityName).join(", ")} · ${formatDate(visit.day)}`}
          meta={`${visit.studies.length} Serien · ${visit.instances} Bilder`}
          action={
            <a
              href={viewerUrl(viewerBase, visit.studies.map((s) => s.study_uid))}
              target="_blank"
              rel="noopener noreferrer"
              className="bg-accent rounded-md px-3 py-1.5 font-medium text-white"
            >
              Im Viewer öffnen ↗
            </a>
          }
          flush
        >
          <table className="kis-table">
            <thead>
              <tr>
                <th>Serie</th>
                <th>Sequenz (DICOM)</th>
                <th>Region</th>
                <th className="text-right">Bilder</th>
              </tr>
            </thead>
            <tbody>
              {visit.studies.map((study) => (
                <tr key={study.id}>
                  <td className="font-medium">{study.description ?? "—"}</td>
                  <td className="text-ink-2 font-mono text-[12px]">{study.series[0]?.description ?? "—"}</td>
                  <td className="text-ink-2">{study.series[0]?.body_site ?? "—"}</td>
                  <td className="tabular text-right">{study.number_of_instances ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {visit.note && (
            <p className="border-warning/30 bg-warning-soft text-warning m-3 rounded-md border px-3 py-2 text-[12px]">
              {visit.note}
            </p>
          )}
        </Panel>
      ))}

      {metadataOnly.length > 0 && (
        <Panel
          title="Weitere Bildgebung"
          meta="nur Befunddaten aus der Akte, keine Bilder im Archiv"
          flush
        >
          <table className="kis-table">
            <thead>
              <tr>
                <th>Datum</th>
                <th>Modalität</th>
                <th>Untersuchung</th>
                <th>Einrichtung</th>
                <th aria-label="Status" />
              </tr>
            </thead>
            <tbody>
              {metadataOnly.map((study) => (
                <tr key={study.id}>
                  <td className="tabular whitespace-nowrap">{formatDate(study.started)}</td>
                  <td>{study.modalities.map(modalityName).join(", ") || "—"}</td>
                  <td>{study.description ? withoutSemanticTag(study.description) : "—"}</td>
                  <td className="text-ink-2 text-[12px]">{study.location ?? "—"}</td>
                  <td>
                    <Badge>keine Bilder</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </div>
  );
}
