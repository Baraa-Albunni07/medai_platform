"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from "recharts";

import type { SeriesValue } from "@/lib/api";
import { formatDate, formatMonthYear, formatValue } from "@/lib/format";

export type ChartSeries = {
  key: string;
  label: string;
  /** CSS color, from the validated categorical slots (--series-1, --series-2). */
  color: string;
  values: SeriesValue[];
};

type Row = { t: number } & Record<string, number>;

/** Merge series on their timestamps, so one tooltip can list every series at that X. */
function mergeRows(series: ChartSeries[]): Row[] {
  const rows = new Map<number, Row>();
  for (const s of series) {
    for (const v of s.values) {
      const t = new Date(v.date).getTime();
      const row = rows.get(t) ?? ({ t } as Row);
      row[s.key] = v.value;
      rows.set(t, row);
    }
  }
  return [...rows.values()].sort((a, b) => a.t - b.t);
}

/**
 * Time-series line chart for lab results and vital signs.
 * One series: no legend (the panel title names it). Several series: legend
 * plus a direct label at each line's end, so identity never relies on color.
 */
export function TrendChart({
  series,
  unit,
  height = 240,
  compact = false,
}: {
  series: ChartSeries[];
  unit: string;
  height?: number;
  compact?: boolean;
}) {
  const data = mergeRows(series);
  const multi = series.length > 1;

  return (
    <div>
      {multi && (
        <ul className="text-ink-2 mb-1 flex gap-4 text-[12px]" aria-label="Legende">
          {series.map((s) => (
            <li key={s.key} className="flex items-center gap-1.5">
              <span className="inline-block h-0.5 w-4 rounded" style={{ background: s.color }} />
              {s.label}
            </li>
          ))}
        </ul>
      )}
      <div style={{ height }} className="w-full">
        <LineChart
          responsive
          style={{ width: "100%", height: "100%" }}
          data={data}
          margin={{ top: 10, right: compact ? 34 : 44, bottom: 0, left: compact ? -12 : 0 }}
          accessibilityLayer
        >
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis
            dataKey="t"
            type="number"
            scale="time"
            domain={["dataMin", "dataMax"]}
            padding={{ left: 10, right: 10 }}
            tickFormatter={formatMonthYear}
            tick={{ fill: "var(--ink-3)", fontSize: 11 }}
            stroke="var(--axis)"
            tickLine={false}
            minTickGap={compact ? 28 : 48}
          />
          <YAxis
            domain={["auto", "auto"]}
            tick={{ fill: "var(--ink-3)", fontSize: 11 }}
            tickFormatter={formatValue}
            axisLine={false}
            tickLine={false}
            width={compact ? 40 : 48}
          />
          <Tooltip
            content={(props) => <ChartTooltip {...props} series={series} unit={unit} />}
            cursor={{ stroke: "var(--axis)", strokeWidth: 1 }}
            isAnimationActive={false}
          />
          {series.map((s) => {
            const lastT = new Date(s.values[s.values.length - 1]?.date ?? 0).getTime();
            return (
              <Line
                key={s.key}
                dataKey={s.key}
                name={s.label}
                type="linear"
                connectNulls
                stroke={s.color}
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
                dot={{ r: compact ? 3 : 4, fill: s.color, stroke: "var(--surface)", strokeWidth: 2 }}
                activeDot={{ r: 5, fill: s.color, stroke: "var(--surface)", strokeWidth: 2 }}
                isAnimationActive={false}
                // Selective direct label: the latest value at the line's end.
                label={({ x, y, value, index }) =>
                  index !== undefined && data[index]?.t === lastT && value !== undefined ? (
                    <text x={Number(x) + 8} y={Number(y)} dy={4} fill="var(--ink)" fontSize={11.5} fontWeight={600}>
                      {formatValue(Number(value))}
                    </text>
                  ) : null
                }
              />
            );
          })}
        </LineChart>
      </div>
    </div>
  );
}

function ChartTooltip({
  active,
  payload,
  series,
  unit,
}: TooltipContentProps & { series: ChartSeries[]; unit: string }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload as Row;
  return (
    <div className="border-line bg-surface rounded-md border px-2.5 py-1.5 text-[12px] shadow-md">
      <div className="text-ink-3 mb-0.5">{formatDate(new Date(row.t).toISOString())}</div>
      {series.map((s) =>
        row[s.key] === undefined ? null : (
          <div key={s.key} className="flex items-center gap-2">
            <span className="inline-block h-0.5 w-3 rounded" style={{ background: s.color }} />
            <span className="text-ink text-[13px] font-semibold">
              {formatValue(row[s.key])} <span className="text-ink-3 font-normal">{unit}</span>
            </span>
            {series.length > 1 && <span className="text-ink-3">{s.label}</span>}
          </div>
        ),
      )}
    </div>
  );
}
