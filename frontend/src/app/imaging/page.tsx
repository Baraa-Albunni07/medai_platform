import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Empty, PageHeader, Panel } from "@/components/ui";
import { type ArchivedStudy, getArchive } from "@/lib/api";
import { formatDate, formatPatientName, shortId } from "@/lib/format";
import { groupByDay, modalityName, viewerUrl } from "@/lib/imaging";

export const metadata: Metadata = { title: "Bildarchiv" };

export default function ArchivePage() {
  return (
    <div className="p-4">
      <Suspense fallback={<div className="border-line bg-surface h-96 animate-pulse rounded-md border" />}>
        <Archive />
      </Suspense>
    </div>
  );
}

async function Archive() {
  const studies = await getArchive();
  const viewerBase = process.env.VIEWER_URL ?? "http://localhost:3001";

  // One row per examination: a patient's studies of one day.
  const byPatient = new Map<string, ArchivedStudy[]>();
  for (const study of studies) {
    const key = study.patient?.id ?? "unbekannt";
    byPatient.set(key, [...(byPatient.get(key) ?? []), study]);
  }
  const rows = [...byPatient.values()]
    .flatMap((group) => groupByDay(group).map((visit) => ({ visit, patient: group[0].patient })))
    .sort((a, b) => b.visit.day.localeCompare(a.visit.day));
  const images = studies.reduce((sum, s) => sum + (s.number_of_instances ?? 0), 0);

  return (
    <>
      <PageHeader
        title="Bildarchiv"
        meta={`${rows.length} Untersuchungen · ${studies.length} Serien · ${images} Bilder in Orthanc`}
      >
        <a
          href={viewerBase}
          target="_blank"
          rel="noopener noreferrer"
          className="border-line-strong text-ink-2 hover:bg-surface-2 rounded-md border px-3 py-1.5"
        >
          Studienliste im Viewer ↗
        </a>
      </PageHeader>

      <Panel title="Untersuchungen im Archiv" flush>
        {rows.length === 0 ? (
          <Empty>
            Das Archiv ist leer. Bilder laden mit <code className="text-[12px]">docker compose run --rm imaging-import</code>.
          </Empty>
        ) : (
          <table className="kis-table">
            <thead>
              <tr>
                <th>Datum</th>
                <th>Patient</th>
                <th>Modalität</th>
                <th>Serien</th>
                <th className="text-right">Bilder</th>
                <th aria-label="Aktionen" />
              </tr>
            </thead>
            <tbody>
              {rows.map(({ visit, patient }) => (
                <tr key={`${patient?.id}-${visit.day}`}>
                  <td className="tabular whitespace-nowrap">{formatDate(visit.day)}</td>
                  <td>
                    {patient ? (
                      <Link href={`/patients/${patient.id}/imaging`} className="text-accent font-medium hover:underline">
                        {formatPatientName(patient.family, patient.given, patient.name)}
                      </Link>
                    ) : (
                      "—"
                    )}
                    {patient && <div className="text-ink-3 tabular text-[12px]">PID {shortId(patient.mrn ?? patient.id)}</div>}
                  </td>
                  <td>{visit.modalities.map(modalityName).join(", ")}</td>
                  <td className="text-ink-2">
                    {visit.studies.map((s) => (s.description ?? "").split(",").pop()?.trim()).join(", ")}
                  </td>
                  <td className="tabular text-right">{visit.instances}</td>
                  <td className="text-right">
                    <a
                      href={viewerUrl(viewerBase, visit.studies.map((s) => s.study_uid))}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="bg-accent rounded-md px-2.5 py-1 text-[12px] font-medium text-white"
                    >
                      Im Viewer öffnen ↗
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>

      <p className="text-ink-3 mt-3 text-[12px]">
        Öffentliche, anonymisierte MRT-Daten aus TCIA UPENN-GBM (CC BY 4.0). Die Zuordnung zu Patienten ist eine
        Demo-Verknüpfung; die Bilder stammen nicht von diesen Patienten.
      </p>
    </>
  );
}
