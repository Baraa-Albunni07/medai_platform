import { Suspense } from "react";

import {
  EcgAnalysisPanel,
  EcgAnalysisProvider,
  EcgEvidenceLegend,
  EcgEvidenceOverlay,
} from "@/components/patient/EcgAnalysis";
import { EcgChart } from "@/components/patient/EcgChart";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { Badge, Empty, Panel } from "@/components/ui";
import { getEcg, getEcgAnalyses, getEcgs, type Ecg } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { orNotFound } from "@/lib/load";

// Recordings shown as a full 12-lead chart; older ones are listed below.
const CHARTS = 3;

export default function EcgPage({ params }: PageProps<"/patients/[id]/ecg">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <Ecgs params={params} />
    </Suspense>
  );
}

async function Ecgs({ params }: Pick<PageProps<"/patients/[id]/ecg">, "params">) {
  const { id } = await params;
  const ecgs = await orNotFound(getEcgs(id));
  const shown = ecgs.slice(0, CHARTS);
  const [details, analyses] = await Promise.all([
    Promise.all(shown.map((ecg) => orNotFound(getEcg(id, ecg.id)))),
    Promise.all(shown.map((ecg) => orNotFound(getEcgAnalyses(id, ecg.id)))),
  ]);
  const older = ecgs.slice(CHARTS);

  return (
    <div className="space-y-3">
      <h2 className="text-[15px] font-semibold">
        EKG <span className="text-ink-3 font-normal">({ecgs.length} Aufnahmen)</span>
      </h2>

      {ecgs.length === 0 && (
        <Panel title="EKG">
          <Empty>Kein EKG dokumentiert.</Empty>
        </Panel>
      )}

      {details.map((ecg, i) => (
        // keyed by the newest analysis: a new one resets what is highlighted
        <EcgAnalysisProvider key={`${ecg.id}-${analyses[i][0]?.id ?? "none"}`} analyses={analyses[i]}>
          <Panel
            title={`12-Kanal-EKG · ${formatDateTime(ecg.recorded)}`}
            meta={ecg.source_id ? `PTB-XL ecg_id ${ecg.source_id}` : undefined}
          >
            <div className="space-y-3">
              <EcgChart ecg={ecg} overlay={<EcgEvidenceOverlay />} />
              <EcgEvidenceLegend />
              <EcgReport ecg={ecg} />
              {ecg.note && (
                <p className="border-warning/30 bg-warning-soft text-warning rounded-md border px-3 py-2 text-[12px]">
                  {ecg.note}
                </p>
              )}
            </div>
          </Panel>
          <EcgAnalysisPanel patientId={id} ecgId={ecg.id} />
        </EcgAnalysisProvider>
      ))}

      {older.length > 0 && (
        <Panel title="Ältere EKGs" flush>
          <table className="kis-table">
            <thead>
              <tr>
                <th>Aufnahme</th>
                <th>Befund</th>
              </tr>
            </thead>
            <tbody>
              {older.map((ecg) => (
                <tr key={ecg.id}>
                  <td className="tabular whitespace-nowrap">{formatDateTime(ecg.recorded)}</td>
                  <td>{ecg.conclusion ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </div>
  );
}

function EcgReport({ ecg }: { ecg: Ecg }) {
  if (!ecg.conclusion && ecg.findings.length === 0) {
    return <p className="text-ink-3 text-[13px]">Kein schriftlicher Befund zu dieser Aufnahme.</p>;
  }
  return (
    <section aria-label="Schriftlicher Befund" className="border-line rounded-md border px-3 py-2">
      <h3 className="text-ink-3 text-[11px] font-medium uppercase tracking-wide">
        Befund · {ecg.performer ?? "ohne Angabe"}
      </h3>
      {ecg.conclusion && <p className="mt-1 text-[13px]">„{ecg.conclusion}“</p>}
      {ecg.findings.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Kodierte Aussagen (SCP-ECG)">
          {ecg.findings.map((finding) => (
            <li key={finding.code}>
              <Badge>
                <span className="font-mono">{finding.code}</span> {finding.display}
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
