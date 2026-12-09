import type { EcgDetail } from "@/lib/api";
import {
  calibrationPath,
  HEIGHT_MM,
  layoutTraces,
  leadChangeMarks,
  MM_PER_MV,
  MM_PER_SECOND,
  rowBaselines,
  type Signal,
  WIDTH_MM,
} from "@/lib/ecg";

/**
 * 12-lead ECG on red grid paper (1 mm and 5 mm squares), 25 mm/s and 10 mm/mV,
 * drawn as SVG in millimetre units so it scales with the page and prints sharp.
 * `overlay` is laid exactly over the paper (e.g. the K1 evidence heatmap).
 */
export function EcgChart({ ecg, overlay }: { ecg: EcgDetail; overlay?: React.ReactNode }) {
  const leads: Record<string, Signal> = Object.fromEntries(
    ecg.leads.map((lead) => [
      lead.name,
      { samples: lead.samples, rate: ecg.sampling_rate, origin: ecg.origin, factor: ecg.factor },
    ]),
  );
  const traces = layoutTraces(leads);
  const patternId = `ecg-grid-${ecg.id}`;

  return (
    <figure className="m-0">
      <div className="relative">
        <svg
          viewBox={`0 0 ${WIDTH_MM} ${HEIGHT_MM}`}
          className="block h-auto w-full rounded-sm bg-white"
          role="img"
          aria-label={`12-Kanal-EKG, ${MM_PER_SECOND} mm/s, ${MM_PER_MV} mm/mV`}
        >
          <defs>
            <pattern id={`${patternId}-small`} width="1" height="1" patternUnits="userSpaceOnUse">
              <path d="M1 0H0V1" fill="none" stroke="#f6cfcf" strokeWidth="0.06" />
            </pattern>
            <pattern id={patternId} width="5" height="5" patternUnits="userSpaceOnUse">
              <rect width="5" height="5" fill={`url(#${patternId}-small)`} />
              <path d="M5 0H0V5" fill="none" stroke="#e99b9b" strokeWidth="0.14" />
            </pattern>
          </defs>
          <rect width={WIDTH_MM} height={HEIGHT_MM} fill={`url(#${patternId})`} />
          <g fill="none" stroke="#111" strokeWidth="0.22" strokeLinejoin="round">
            {rowBaselines().map((y) => (
              <path key={y} d={calibrationPath(y)} />
            ))}
            <path d={leadChangeMarks()} />
            {traces.map((trace, i) => (
              <path key={`${trace.lead}-${i}`} d={trace.path} />
            ))}
          </g>
          {/* white halo keeps the lead names readable where a trace runs through */}
          <g
            fill="#111"
            stroke="#fff"
            strokeWidth="0.9"
            paintOrder="stroke"
            fontSize="3.2"
            fontFamily="ui-sans-serif, system-ui, sans-serif"
          >
            {traces.map((trace, i) => (
              <text key={`${trace.lead}-label-${i}`} x={trace.label.x} y={trace.label.y}>
                {trace.lead}
              </text>
            ))}
          </g>
        </svg>
        {overlay}
      </div>
      <figcaption className="text-ink-3 mt-1 text-[11px]">
        {MM_PER_SECOND} mm/s · {MM_PER_MV} mm/mV · {ecg.sampling_rate} Hz · Eichzacke 1 mV · Grundlinie je
        Abschnitt zur Anzeige mittig gesetzt
      </figcaption>
    </figure>
  );
}
