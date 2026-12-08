import { Suspense } from "react";

import { EncounterClassBadge } from "@/components/patient/badges";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { StatusActions } from "@/components/patient/StatusActions";
import { Sparkline } from "@/components/Sparkline";
import { Badge, Empty, Panel, PanelLink } from "@/components/ui";
import {
  type Allergy,
  type Encounter,
  getAllergies,
  getConditions,
  getEncounters,
  getLabs,
  getMedications,
  getVitals,
  type ObservationSeries,
} from "@/lib/api";
import { findSeries, labName, VITAL } from "@/lib/clinical";
import { formatDate, formatValue, withoutSemanticTag } from "@/lib/format";
import { groupByCode, groupByDrug, isNonDisease } from "@/lib/grouping";
import { allergyCategoryLabel, criticalityLabel, unitLabel } from "@/lib/labels";
import { orNotFound } from "@/lib/load";
import { IN_ERROR } from "@/lib/statusActions";
import { Can } from "@/components/auth/MeProvider";

export default function OverviewPage({ params }: PageProps<"/patients/[id]">) {
  return (
    <Suspense fallback={<RecordSkeleton />}>
      <Overview params={params} />
    </Suspense>
  );
}

// Key lab tests shown on the overview, in clinical reading order.
const KEY_LABS = ["4548-4", "2339-0", "2345-7", "38483-4", "2160-0", "33914-3", "18262-6", "718-7", "6690-2"];

async function Overview({ params }: Pick<PageProps<"/patients/[id]">, "params">) {
  const { id } = await params;
  const [vitals, conditions, medications, allergies, encounters, labs] = await orNotFound(
    Promise.all([
      getVitals(id),
      getConditions(id),
      getMedications(id),
      getAllergies(id),
      getEncounters(id),
      getLabs(id),
    ]),
  );

  const base = `/patients/${id}`;
  const activeConditions = groupByCode(conditions.filter((c) => !isNonDisease(c))).filter((g) => g.active);
  const currentMeds = groupByDrug(medications).filter((g) => g.active);
  const keyLabs = KEY_LABS.map((code) => findSeries(labs, code)).filter((s): s is ObservationSeries => !!s);

  return (
    <div className="space-y-3">
      <Panel title="Vitalwerte" meta="letzte Messung je Parameter" action={<PanelLink href={`${base}/vitals`}>Verlauf</PanelLink>}>
        <VitalTiles vitals={vitals} />
      </Panel>

      <div className="grid gap-3 lg:grid-cols-3">
        <Panel
          title="Aktive Diagnosen"
          meta={activeConditions.length}
          action={<PanelLink href={`${base}/conditions`}>Alle</PanelLink>}
          flush
        >
          {activeConditions.length === 0 ? (
            <Empty>Keine aktiven Diagnosen.</Empty>
          ) : (
            <ul className="divide-line divide-y">
              {activeConditions.map((g) => (
                <li key={g.latest.id} className="flex items-baseline gap-2 px-3 py-1.5">
                  <span className="flex-1 font-medium">{g.display}</span>
                  <span className="text-ink-3 tabular whitespace-nowrap text-[12px]">seit {formatDate(g.firstOnset)}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel
          title="Aktuelle Medikation"
          meta={currentMeds.length}
          action={<PanelLink href={`${base}/medications`}>Alle</PanelLink>}
          flush
        >
          {currentMeds.length === 0 ? (
            <Empty>Keine aktive Medikation.</Empty>
          ) : (
            <ul className="divide-line divide-y">
              {currentMeds.map((g) => (
                <li key={g.latest.id} className="px-3 py-1.5">
                  <div className="font-medium">{g.display}</div>
                  <div className="text-ink-3 text-[12px]">
                    {g.latest.reason ? `${withoutSemanticTag(g.latest.reason)} · ` : ""}seit {formatDate(g.firstOrdered)}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel
          title="Allergien & Unverträglichkeiten"
          meta={allergies.length}
          action={
            <Can area="allergies">
              <PanelLink href={`${base}/document/allergy`}>Neu</PanelLink>
            </Can>
          }
          flush
        >
          <AllergyList allergies={allergies} patientId={id} />
        </Panel>
      </div>

      <div className="grid gap-3 lg:grid-cols-5">
        <Panel
          title="Letzte Besuche"
          meta={`${encounters.length} gesamt`}
          action={<PanelLink href={`${base}/encounters`}>Verlauf</PanelLink>}
          flush
          className="lg:col-span-3"
        >
          <RecentEncounters encounters={encounters.slice(0, 7)} />
        </Panel>

        <Panel
          title="Laborwerte"
          meta="letzte Werte"
          action={<PanelLink href={`${base}/labs`}>Laborbefund</PanelLink>}
          flush
          className="lg:col-span-2"
        >
          {keyLabs.length === 0 ? (
            <Empty>Keine Laborwerte vorhanden.</Empty>
          ) : (
            <table className="kis-table">
              <thead>
                <tr>
                  <th>Parameter</th>
                  <th className="text-right">Wert</th>
                  <th>Datum</th>
                  <th>Verlauf</th>
                </tr>
              </thead>
              <tbody>
                {keyLabs.map((s) => (
                  <tr key={s.code.code}>
                    <td>{labName(s)}</td>
                    <td className="tabular whitespace-nowrap text-right">
                      <span className="font-semibold">{formatValue(s.latest.value)}</span>{" "}
                      <span className="text-ink-3 text-[12px]">{unitLabel(s.unit)}</span>
                    </td>
                    <td className="text-ink-3 tabular text-[12px]">{formatDate(s.latest.date)}</td>
                    <td>
                      <Sparkline values={s.values} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
      </div>
    </div>
  );
}

const STALE_AFTER_MS = 180 * 24 * 60 * 60 * 1000;

function VitalTiles({ vitals }: { vitals: ObservationSeries[] }) {
  const sys = findSeries(vitals, VITAL.systolic);
  const dia = findSeries(vitals, VITAL.diastolic);
  const tiles: { label: string; series?: ObservationSeries; value?: string }[] = [
    {
      label: "Blutdruck",
      series: sys,
      value: sys && dia ? `${formatValue(sys.latest.value)}/${formatValue(dia.latest.value)}` : undefined,
    },
    { label: "Herzfrequenz", series: findSeries(vitals, VITAL.heartRate) },
    { label: "Atemfrequenz", series: findSeries(vitals, VITAL.respiratoryRate) },
    { label: "SpO₂", series: findSeries(vitals, VITAL.oxygenSaturation) },
    { label: "Temperatur", series: findSeries(vitals, VITAL.temperature) },
    { label: "Gewicht", series: findSeries(vitals, VITAL.weight) },
    { label: "Größe", series: findSeries(vitals, VITAL.height) },
    { label: "BMI", series: findSeries(vitals, VITAL.bmi) },
  ];

  if (vitals.length === 0) return <p className="text-ink-3">Keine Vitalwerte erfasst.</p>;

  // A value not re-measured for months must not read like a current one
  // (e.g. a fever from an infection years ago): show it muted, marked "älter".
  const newest = Math.max(...vitals.map((s) => new Date(s.latest.date).getTime()));
  const isStale = (s: ObservationSeries) => newest - new Date(s.latest.date).getTime() > STALE_AFTER_MS;

  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-line bg-[var(--border)] sm:grid-cols-4 xl:grid-cols-8">
      {tiles.map((tile) => (
        <div key={tile.label} className="bg-surface px-3 py-2">
          <div className="text-ink-3 text-[11px] font-medium uppercase tracking-wide">{tile.label}</div>
          {tile.series ? (
            <>
              <div className="mt-0.5 flex items-baseline gap-1">
                <span
                  className={`tabular text-[18px] leading-tight ${isStale(tile.series) ? "text-ink-3 font-normal" : "font-semibold"}`}
                >
                  {tile.value ?? formatValue(tile.series.latest.value)}
                </span>
                <span className="text-ink-3 text-[11.5px]">{unitLabel(tile.series.unit)}</span>
              </div>
              <div className="mt-1 flex items-center justify-between gap-2">
                <span className="text-ink-3 tabular text-[11px]">
                  {formatDate(tile.series.latest.date)}
                  {isStale(tile.series) && " · älter"}
                </span>
                <Sparkline values={tile.series.values} width={48} height={16} />
              </div>
            </>
          ) : (
            <div className="text-ink-3 mt-0.5 text-[18px] leading-tight">—</div>
          )}
        </div>
      ))}
    </div>
  );
}

function AllergyList({ allergies, patientId }: { allergies: Allergy[]; patientId: string }) {
  if (allergies.length === 0) return <Empty>Keine bekannten Allergien.</Empty>;
  return (
    <ul className="divide-line divide-y">
      {allergies.map((a) => (
        <li key={a.id} className="px-3 py-1.5">
          <div className="flex items-center gap-2">
            <span className="flex-1 font-medium">{withoutSemanticTag(a.display)}</span>
            {a.criticality === "high" ? (
              <Badge tone="critical">Kritikalität {criticalityLabel(a.criticality)}</Badge>
            ) : (
              <Badge>{a.categories.map(allergyCategoryLabel).join(", ") || "—"}</Badge>
            )}
          </div>
          <div className="flex items-start gap-2">
            <div className="text-ink-3 flex-1 text-[12px]">
              {a.reactions.length > 0 && <>Reaktion: {a.reactions.map(withoutSemanticTag).join(", ")}</>}
            </div>
            <StatusActions
              patientId={patientId}
              kind="allergies"
              ids={[a.id]}
              actions={[{ status: "inactive", label: "Inaktiv" }, IN_ERROR]}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

function RecentEncounters({ encounters }: { encounters: Encounter[] }) {
  if (encounters.length === 0) return <Empty>Keine Besuche dokumentiert.</Empty>;
  return (
    <table className="kis-table">
      <thead>
        <tr>
          <th>Datum</th>
          <th>Art</th>
          <th>Anlass</th>
          <th>Behandler</th>
        </tr>
      </thead>
      <tbody>
        {encounters.map((e) => (
          <tr key={e.id}>
            <td className="tabular whitespace-nowrap">{formatDate(e.start)}</td>
            <td>
              <EncounterClassBadge code={e.class_code} />
            </td>
            <td>
              <div>{e.type ? withoutSemanticTag(e.type) : "—"}</div>
              {e.reason && <div className="text-ink-3 text-[12px]">{withoutSemanticTag(e.reason)}</div>}
            </td>
            <td className="text-ink-2 whitespace-nowrap text-[12px]">{e.practitioner ?? "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
