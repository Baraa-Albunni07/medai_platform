import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { EncounterClassBadge } from "@/components/patient/badges";
import { RecentPatients } from "@/components/RecentPatients";
import { Empty, Panel, PanelLink } from "@/components/ui";
import { getArchive, getWorklist } from "@/lib/api";
import { formatDate, formatDateTime, formatPatientName, withoutSemanticTag } from "@/lib/format";
import { groupByDay, modalityName } from "@/lib/imaging";
import { Can, MyName } from "@/components/auth/MeProvider";

export const metadata: Metadata = { title: "Arbeitsplatz" };

export default function StartPage() {
  return (
    <div className="space-y-3 p-4">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <h1 className="text-[18px] font-semibold tracking-tight">Arbeitsplatz</h1>
          <p className="text-ink-3 text-[12px]">
            Angemeldet als <MyName withRole /> · Forschungsprototyp mit synthetischen Daten
          </p>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          <Can area="patients">
            <Link href="/patients/new" className="bg-accent rounded-md px-3 py-1.5 font-medium text-white">
              + Neuer Patient
            </Link>
          </Can>
          <Link href="/patients" className="border-line-strong text-ink-2 hover:bg-surface-2 rounded-md border px-3 py-1.5">
            Patient suchen
          </Link>
          <Link href="/imaging" className="border-line-strong text-ink-2 hover:bg-surface-2 rounded-md border px-3 py-1.5">
            Bildarchiv
          </Link>
        </div>
      </div>
      <Suspense fallback={<div className="border-line bg-surface h-[420px] animate-pulse rounded-md border" />}>
        <Dashboard />
      </Suspense>
    </div>
  );
}

async function Dashboard() {
  const [worklist, archive] = await Promise.all([getWorklist(), getArchive()]);
  const tiles = [
    { label: "Patienten", value: worklist.patients_total, href: "/patients" },
    { label: "davon in MedAI angelegt", value: worklist.patients_registered },
    { label: "Offene Besuche", value: worklist.open_encounters_total },
    { label: "Serien im Bildarchiv", value: worklist.archived_studies, href: "/imaging" },
  ];

  // Latest imaging examinations: a patient's archived studies of one day.
  const byPatient = new Map<string, typeof archive>();
  for (const study of archive) {
    const key = study.patient?.id ?? "?";
    byPatient.set(key, [...(byPatient.get(key) ?? []), study]);
  }
  const examinations = [...byPatient.values()]
    .flatMap((group) => groupByDay(group).map((visit) => ({ visit, patient: group[0].patient })))
    .sort((a, b) => b.visit.day.localeCompare(a.visit.day))
    .slice(0, 5);

  return (
    <>
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-line bg-[var(--border)] lg:grid-cols-4">
        {tiles.map((tile) => {
          const body = (
            <>
              <div className="text-ink-3 text-[11px] font-medium uppercase tracking-wide">{tile.label}</div>
              <div className="tabular mt-0.5 text-[24px] font-semibold leading-tight">{tile.value.toLocaleString("de-DE")}</div>
            </>
          );
          return tile.href ? (
            <Link key={tile.label} href={tile.href} className="bg-surface hover:bg-surface-2 px-4 py-3">
              {body}
            </Link>
          ) : (
            <div key={tile.label} className="bg-surface px-4 py-3">
              {body}
            </div>
          );
        })}
      </div>

      <div className="grid gap-3 lg:grid-cols-5">
        <Panel title="Offene Besuche" meta={worklist.open_encounters_total} flush className="lg:col-span-3">
          {worklist.open_encounters.length === 0 ? (
            <Empty>Keine offenen Besuche.</Empty>
          ) : (
            <table className="kis-table">
              <thead>
                <tr>
                  <th>Beginn</th>
                  <th>Patient</th>
                  <th>Art</th>
                  <th>Grund</th>
                </tr>
              </thead>
              <tbody>
                {worklist.open_encounters.map((e) => (
                  <tr key={e.id}>
                    <td className="tabular whitespace-nowrap">{formatDateTime(e.start)}</td>
                    <td>
                      {e.patient ? (
                        <Link href={`/patients/${e.patient.id}/encounters`} className="text-accent font-medium hover:underline">
                          {formatPatientName(e.patient.family, e.patient.given, e.patient.name)}
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      <EncounterClassBadge code={e.class_code} />
                    </td>
                    <td className="text-ink-2">{e.reason ? withoutSemanticTag(e.reason) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>

        <Panel title="Zuletzt geöffnet" meta="in diesem Browser" flush className="lg:col-span-2">
          <RecentPatients />
        </Panel>
      </div>

      <Panel title="Neueste Bildgebung" action={<PanelLink href="/imaging">Bildarchiv</PanelLink>} flush>
        {examinations.length === 0 ? (
          <Empty>Keine Bilder im Archiv.</Empty>
        ) : (
          <table className="kis-table">
            <tbody>
              {examinations.map(({ visit, patient }) => (
                <tr key={`${patient?.id}-${visit.day}`}>
                  <td className="tabular w-28 whitespace-nowrap">{formatDate(visit.day)}</td>
                  <td>
                    {patient ? (
                      <Link href={`/patients/${patient.id}/imaging`} className="text-accent font-medium hover:underline">
                        {formatPatientName(patient.family, patient.given, patient.name)}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="text-ink-2">
                    {visit.modalities.map(modalityName).join(", ")} · {visit.studies.length} Serien · {visit.instances} Bilder
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </>
  );
}
