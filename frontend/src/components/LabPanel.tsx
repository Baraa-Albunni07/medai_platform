"use client";

import { useMemo, useState } from "react";

import { Card } from "@/components/Card";
import { LabChart } from "@/components/LabChart";
import { Sparkline } from "@/components/Sparkline";
import type { LabSeries } from "@/lib/api";
import { formatDate, formatValue } from "@/lib/format";

const seriesKey = (s: LabSeries) => `${s.code.system}|${s.code.code}`;

export function LabPanel({ series }: { series: LabSeries[] }) {
  // Start with the test measured most often: the most informative curve.
  const initial = useMemo(
    () => series.reduce<LabSeries | null>((best, s) => (!best || s.values.length > best.values.length ? s : best), null),
    [series],
  );
  const [selectedKey, setSelectedKey] = useState(initial ? seriesKey(initial) : null);
  const [showTable, setShowTable] = useState(false);
  const selected = series.find((s) => seriesKey(s) === selectedKey) ?? initial;

  if (!selected) {
    return (
      <Card title="Lab results">
        <p className="text-ink-muted text-sm">No numeric lab results recorded.</p>
      </Card>
    );
  }

  return (
    <Card title="Lab results" aside={<span className="text-ink-muted text-xs">{series.length} tests</span>}>
      <div className="space-y-4">
        <div>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="font-medium">
              {selected.display}
              {selected.unit && <span className="text-ink-muted font-normal"> ({selected.unit})</span>}
            </h3>
            <button
              onClick={() => setShowTable((v) => !v)}
              className="text-accent text-xs hover:underline"
              aria-expanded={showTable}
            >
              {showTable ? "Show chart" : "Show table"}
            </button>
          </div>
          <p className="text-ink-muted text-xs">
            {selected.values.length} {selected.values.length === 1 ? "measurement" : "measurements"}
            {selected.values.length > 1 &&
              ` · ${formatDate(selected.values[0].date)} – ${formatDate(selected.latest.date)}`}
            {" · "}LOINC {selected.code.code}
          </p>
          <div className="mt-2">
            {showTable ? <ValueTable series={selected} /> : <LabChart series={selected} />}
          </div>
        </div>

        <ul className="border-line max-h-96 divide-y divide-[var(--border)] overflow-y-auto rounded-md border">
          {series.map((s) => {
            const isSelected = seriesKey(s) === seriesKey(selected);
            return (
              <li key={seriesKey(s)}>
                <button
                  onClick={() => setSelectedKey(seriesKey(s))}
                  aria-pressed={isSelected}
                  className={`flex w-full items-center gap-3 px-3 py-2 text-left text-sm hover:bg-[var(--page)] ${
                    isSelected ? "bg-[var(--page)] shadow-[inset_3px_0_0_var(--accent)]" : ""
                  }`}
                >
                  <span className="min-w-0 flex-1 truncate" title={s.display}>
                    {s.display}
                  </span>
                  <Sparkline values={s.values} />
                  <span className="tabular w-24 shrink-0 text-right">
                    <span className="font-medium">{formatValue(s.latest.value)}</span>{" "}
                    <span className="text-ink-muted text-xs">{s.unit}</span>
                  </span>
                  <span className="text-ink-muted tabular hidden w-24 shrink-0 text-right text-xs sm:block">
                    {formatDate(s.latest.date)}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </Card>
  );
}

/** Table view: every value reachable without hovering (accessibility). */
function ValueTable({ series }: { series: LabSeries }) {
  return (
    <div className="max-h-64 overflow-y-auto">
      <table className="w-full text-sm">
        <thead className="text-ink-muted text-left text-xs">
          <tr>
            <th className="py-1 font-medium">Date</th>
            <th className="py-1 text-right font-medium">Value {series.unit && `(${series.unit})`}</th>
          </tr>
        </thead>
        <tbody className="tabular">
          {[...series.values].reverse().map((v) => (
            <tr key={v.observation_id} className="border-line border-t">
              <td className="py-1">{formatDate(v.date)}</td>
              <td className="py-1 text-right">{formatValue(v.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
