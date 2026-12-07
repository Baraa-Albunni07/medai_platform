import type { LabValue } from "@/lib/api";

/** Tiny trend line for list rows: history in a recessive gray, latest value as accent dot. */
export function Sparkline({ values, width = 72, height = 22 }: { values: LabValue[]; width?: number; height?: number }) {
  const pad = 3;
  const times = values.map((v) => new Date(v.date).getTime());
  const nums = values.map((v) => v.value);
  const [tMin, tMax] = [Math.min(...times), Math.max(...times)];
  const [vMin, vMax] = [Math.min(...nums), Math.max(...nums)];
  const x = (t: number) => (tMax === tMin ? width / 2 : pad + ((t - tMin) / (tMax - tMin)) * (width - 2 * pad));
  const y = (v: number) =>
    vMax === vMin ? height / 2 : height - pad - ((v - vMin) / (vMax - vMin)) * (height - 2 * pad);
  const points = values.map((v, i) => `${x(times[i])},${y(v.value)}`).join(" ");
  const last = values.length - 1;

  return (
    <svg width={width} height={height} aria-hidden="true" className="shrink-0">
      {values.length > 1 && (
        <polyline
          points={points}
          fill="none"
          stroke="var(--spark)"
          strokeWidth={1.5}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      )}
      <circle cx={x(times[last])} cy={y(nums[last])} r={2.5} fill="var(--series-1)" />
    </svg>
  );
}
