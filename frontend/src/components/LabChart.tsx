"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";

import type { LabSeries } from "@/lib/api";
import { formatDate, formatValue } from "@/lib/format";

type Point = { t: number; value: number; id: string };

const monthYear = new Intl.DateTimeFormat("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });

/** Trend chart for one lab test. Single series: no legend, the card title names it. */
export function LabChart({ series }: { series: LabSeries }) {
  const data: Point[] = series.values.map((v) => ({
    t: new Date(v.date).getTime(),
    value: v.value,
    id: v.observation_id,
  }));
  const lastIndex = data.length - 1;

  return (
    <div className="h-64 w-full">
      {/* `responsive` sizes the SVG with plain CSS (replaces the older ResponsiveContainer). */}
      <LineChart
        responsive
        style={{ width: "100%", height: "100%" }}
        data={data}
        margin={{ top: 16, right: 56, bottom: 4, left: 0 }}
        accessibilityLayer
      >
          <CartesianGrid vertical={false} stroke="var(--grid)" strokeWidth={1} />
          <XAxis
            dataKey="t"
            type="number"
            scale="time"
            domain={["dataMin", "dataMax"]}
            padding={{ left: 12, right: 12 }}
            tickFormatter={(t: number) => monthYear.format(t)}
            tick={{ fill: "var(--ink-muted)", fontSize: 11 }}
            stroke="var(--axis)"
            tickLine={false}
            minTickGap={40}
          />
          <YAxis
            domain={["auto", "auto"]}
            tick={{ fill: "var(--ink-muted)", fontSize: 11 }}
            tickFormatter={(v: number) => formatValue(v)}
            axisLine={false}
            tickLine={false}
            width={48}
          />
          <Tooltip
            content={(props) => <ChartTooltip {...props} unit={series.unit} />}
            cursor={{ stroke: "var(--axis)", strokeWidth: 1 }}
            isAnimationActive={false}
          />
          <Line
            dataKey="value"
            type="linear"
            stroke="var(--series-1)"
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
            dot={{ r: 4, fill: "var(--series-1)", stroke: "var(--surface)", strokeWidth: 2 }}
            activeDot={{ r: 5, fill: "var(--series-1)", stroke: "var(--surface)", strokeWidth: 2 }}
            isAnimationActive={false}
            // Selective direct label: only the latest value, at the end of the line.
            label={({ index, x, y, value }) =>
              index === lastIndex ? (
                <text x={Number(x) + 9} y={Number(y)} dy={4} fill="var(--ink)" fontSize={12} fontWeight={600}>
                  {formatValue(Number(value))}
                </text>
              ) : null
            }
          />
      </LineChart>
    </div>
  );
}

function ChartTooltip({ active, payload, unit }: TooltipContentProps & { unit: string | null }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload as Point;
  return (
    <div className="border-line bg-surface rounded-md border px-3 py-2 text-xs shadow-sm">
      <div className="text-ink text-sm font-semibold">
        {formatValue(point.value)} <span className="text-ink-muted font-normal">{unit}</span>
      </div>
      <div className="text-ink-muted">{formatDate(new Date(point.t).toISOString())}</div>
    </div>
  );
}
