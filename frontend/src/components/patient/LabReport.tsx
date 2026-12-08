"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { Sparkline } from "@/components/Sparkline";
import { TrendChart } from "@/components/TrendChart";
import { Empty, Panel, Segmented } from "@/components/ui";
import type { ObservationSeries } from "@/lib/api";
import { LAB_GROUP_ORDER, type LabGroup, labGroup, labName } from "@/lib/clinical";
import { formatDate, formatValue } from "@/lib/format";
import { unitLabel } from "@/lib/labels";
import { Can } from "@/components/auth/MeProvider";

const keyOf = (s: ObservationSeries) => `${s.code.system}|${s.code.code}`;
const dayOf = (iso: string) => iso.slice(0, 10);

/**
 * Cumulative lab report as in clinical systems: parameters grouped by report
 * section, the most recent sampling days as columns, newest on the left.
 */
export function LabReport({ labs, patientId }: { labs: ObservationSeries[]; patientId: string }) {
  const [columnCount, setColumnCount] = useState<"6" | "12">("6");
  const initial = useMemo(
    () => labs.reduce<ObservationSeries | null>((best, s) => (!best || s.values.length > best.values.length ? s : best), null),
    [labs],
  );
  const [selectedKey, setSelectedKey] = useState(initial ? keyOf(initial) : null);
  const selected = labs.find((s) => keyOf(s) === selectedKey) ?? initial;

  const days = useMemo(() => {
    const all = new Set(labs.flatMap((s) => s.values.map((v) => dayOf(v.date))));
    return [...all].sort().reverse();
  }, [labs]);
  const shownDays = days.slice(0, Number(columnCount));

  const groups = useMemo(() => {
    const map = new Map<LabGroup, ObservationSeries[]>();
    for (const s of labs) map.set(labGroup(s), [...(map.get(labGroup(s)) ?? []), s]);
    return LAB_GROUP_ORDER.filter((g) => map.has(g)).map((g) => ({
      group: g,
      series: map.get(g)!.sort((a, b) => labName(a).localeCompare(labName(b), "de")),
    }));
  }, [labs]);

  const newLink = (
    <Can area="labs">
      <Link href={`/patients/${patientId}/document/lab`} className="text-accent text-[12px] font-medium hover:underline">
        + Laborwert
      </Link>
    </Can>
  );

  if (!selected) {
    return (
      <Panel title="Laborbefund" action={newLink}>
        <Empty>Keine numerischen Laborwerte vorhanden.</Empty>
      </Panel>
    );
  }

  return (
    <div className="space-y-3">
      <Panel
        title={labName(selected)}
        meta={`${selected.values.length} ${selected.values.length === 1 ? "Wert" : "Werte"} · ${unitLabel(selected.unit) || "ohne Einheit"} · LOINC ${selected.code.code}`}
      >
        <p className="text-ink-3 -mt-1 mb-2 text-[12px]">{selected.display}</p>
        {selected.values.length > 1 ? (
          <TrendChart
            unit={unitLabel(selected.unit)}
            height={220}
            series={[{ key: "v", label: labName(selected), color: "var(--series-1)", values: selected.values }]}
          />
        ) : (
          <p className="text-ink-3 grid h-24 place-items-center">
            Ein Wert: {formatValue(selected.latest.value)} {unitLabel(selected.unit)} am {formatDate(selected.latest.date)}
          </p>
        )}
      </Panel>

      <Panel
        title="Laborbefund kumulativ"
        meta={`${labs.length} Parameter · ${days.length} Abnahmetage`}
        action={
          <div className="flex items-center gap-3">
          {newLink}
          <Segmented
            label="Anzahl Spalten"
            value={columnCount}
            onChange={setColumnCount}
            options={[
              { value: "6", label: "6 Tage" },
              { value: "12", label: "12 Tage" },
            ]}
          />
          </div>
        }
        flush
      >
        <div className="max-h-[560px] overflow-auto">
          <table className="kis-table">
            <thead>
              <tr>
                <th className="min-w-56">Parameter</th>
                <th>Einheit</th>
                {shownDays.map((day) => (
                  <th key={day} className="tabular text-right">
                    {formatDate(day)}
                  </th>
                ))}
                <th className="print:hidden">Verlauf</th>
              </tr>
            </thead>
            <tbody>
              {groups.map(({ group, series }) => (
                <GroupRows
                  key={group}
                  group={group}
                  series={series}
                  days={shownDays}
                  selectedKey={keyOf(selected)}
                  onSelect={setSelectedKey}
                />
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}

function GroupRows({
  group,
  series,
  days,
  selectedKey,
  onSelect,
}: {
  group: LabGroup;
  series: ObservationSeries[];
  days: string[];
  selectedKey: string;
  onSelect: (key: string) => void;
}) {
  return (
    <>
      <tr>
        <td colSpan={days.length + 3} className="bg-surface-2 text-ink-2 py-1 text-[11.5px] font-semibold">
          {group}
        </td>
      </tr>
      {series.map((s) => {
        const byDay = new Map(s.values.map((v) => [dayOf(v.date), v.value]));
        const isSelected = keyOf(s) === selectedKey;
        return (
          <tr key={keyOf(s)} className={isSelected ? "[&>td]:!bg-accent-soft" : ""}>
            <td>
              <button
                type="button"
                onClick={() => onSelect(keyOf(s))}
                aria-pressed={isSelected}
                title={s.display}
                className={`text-left hover:underline ${isSelected ? "text-accent font-semibold" : "text-ink"}`}
              >
                {labName(s)}
              </button>
            </td>
            <td className="text-ink-3 whitespace-nowrap text-[12px]">{unitLabel(s.unit)}</td>
            {days.map((day) => {
              const value = byDay.get(day);
              return (
                <td key={day} className="tabular text-right">
                  {value !== undefined ? formatValue(value) : <span className="text-ink-3">·</span>}
                </td>
              );
            })}
            <td className="print:hidden">
              <Sparkline values={s.values} />
            </td>
          </tr>
        );
      })}
    </>
  );
}
