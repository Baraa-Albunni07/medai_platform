"use client";

import Link from "next/link";
import { useState } from "react";

import { TrendChart } from "@/components/TrendChart";
import { Empty, Panel, Segmented } from "@/components/ui";
import type { ObservationSeries } from "@/lib/api";
import { findSeries, VITAL, vitalName, vitalShortName } from "@/lib/clinical";
import { formatDate, formatValue } from "@/lib/format";
import { unitLabel } from "@/lib/labels";
import { Can } from "@/components/auth/MeProvider";

const SMALL_CHARTS = [
  VITAL.heartRate,
  VITAL.respiratoryRate,
  VITAL.oxygenSaturation,
  VITAL.temperature,
  VITAL.weight,
  VITAL.height,
  VITAL.bmi,
  VITAL.pain,
];

const TABLE_COLUMNS = [
  VITAL.heartRate,
  VITAL.respiratoryRate,
  VITAL.oxygenSaturation,
  VITAL.temperature,
  VITAL.weight,
  VITAL.height,
  VITAL.bmi,
  VITAL.pain,
];

export function VitalsView({ vitals, patientId }: { vitals: ObservationSeries[]; patientId: string }) {
  const [view, setView] = useState<"charts" | "table">("charts");
  if (vitals.length === 0) {
    return (
      <Panel
        title="Vitalwerte"
        action={
          <Can area="vitals">
            <Link href={`/patients/${patientId}/document/vitals`} className="text-accent text-[12px] font-medium hover:underline">
              + Vitalwerte erfassen
            </Link>
          </Can>
        }
      >
        <Empty>Keine Vitalwerte erfasst.</Empty>
      </Panel>
    );
  }
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-[15px] font-semibold">Vitalwerte</h2>
        <div className="flex items-center gap-3">
        <Can area="vitals">
          <Link href={`/patients/${patientId}/document/vitals`} className="bg-accent rounded-md px-3 py-1.5 font-medium text-white">
            + Vitalwerte erfassen
          </Link>
        </Can>
        <Segmented
          label="Darstellung"
          value={view}
          onChange={setView}
          options={[
            { value: "charts", label: "Diagramme" },
            { value: "table", label: "Tabelle" },
          ]}
        />
        </div>
      </div>
      {view === "charts" ? <Charts vitals={vitals} /> : <VitalsTable vitals={vitals} />}
    </div>
  );
}

function Charts({ vitals }: { vitals: ObservationSeries[] }) {
  const sys = findSeries(vitals, VITAL.systolic);
  const dia = findSeries(vitals, VITAL.diastolic);
  const small = SMALL_CHARTS.map((code) => findSeries(vitals, code)).filter(
    (s): s is ObservationSeries => !!s,
  );
  return (
    <>
      {sys && dia && (
        <Panel
          title="Blutdruck"
          meta={`${formatValue(sys.latest.value)}/${formatValue(dia.latest.value)} mmHg am ${formatDate(sys.latest.date)}`}
        >
          <TrendChart
            unit="mmHg"
            height={260}
            series={[
              { key: "sys", label: "Systolisch", color: "var(--series-1)", values: sys.values },
              { key: "dia", label: "Diastolisch", color: "var(--series-2)", values: dia.values },
            ]}
          />
        </Panel>
      )}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {small.map((s) => (
          <Panel
            key={s.code.code}
            title={vitalName(s)}
            meta={`${formatValue(s.latest.value)} ${unitLabel(s.unit)}`}
          >
            {s.values.length > 1 ? (
              <TrendChart
                compact
                height={150}
                unit={unitLabel(s.unit)}
                series={[{ key: "v", label: vitalName(s), color: "var(--series-1)", values: s.values }]}
              />
            ) : (
              <p className="text-ink-3 grid h-[150px] place-items-center text-center text-[12px]">
                Eine Messung am {formatDate(s.latest.date)}
              </p>
            )}
          </Panel>
        ))}
      </div>
    </>
  );
}

/** Classic vitals sheet: one row per measurement time, newest first. */
function VitalsTable({ vitals }: { vitals: ObservationSeries[] }) {
  const sys = findSeries(vitals, VITAL.systolic);
  const dia = findSeries(vitals, VITAL.diastolic);
  const columns = TABLE_COLUMNS.map((code) => findSeries(vitals, code)).filter(
    (s): s is ObservationSeries => !!s,
  );

  const byDate = new Map<string, Map<string, number>>();
  for (const s of vitals) {
    for (const v of s.values) {
      const row = byDate.get(v.date) ?? new Map<string, number>();
      row.set(s.code.code ?? "", v.value);
      byDate.set(v.date, row);
    }
  }
  const dates = [...byDate.keys()].sort().reverse();

  return (
    <div className="border-line bg-surface overflow-auto rounded-md border">
      <table className="kis-table">
        <thead>
          <tr>
            <th>Datum</th>
            {sys && dia && <th className="text-right">RR (mmHg)</th>}
            {columns.map((s) => (
              <th key={s.code.code} className="text-right">
                {vitalShortName(s)} {unitLabel(s.unit) && `(${unitLabel(s.unit)})`}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular">
          {dates.map((date) => {
            const row = byDate.get(date)!;
            const s = row.get(VITAL.systolic);
            const d = row.get(VITAL.diastolic);
            return (
              <tr key={date}>
                <td className="whitespace-nowrap">{formatDate(date)}</td>
                {sys && dia && (
                  <td className="text-right">{s !== undefined && d !== undefined ? `${formatValue(s)}/${formatValue(d)}` : "—"}</td>
                )}
                {columns.map((c) => {
                  const value = row.get(c.code.code ?? "");
                  return (
                    <td key={c.code.code} className="text-right">
                      {value !== undefined ? formatValue(value) : <span className="text-ink-3">—</span>}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
