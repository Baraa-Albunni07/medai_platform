import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { Badge, Empty, PageHeader, Panel } from "@/components/ui";
import type { EcgValidation, ValidationMetric } from "@/lib/api";
import { getEcgModuleStatus, getRecentEcgAnalyses } from "@/lib/api";
import { formatMetric, positiveLabels } from "@/lib/ecgAnalysis";
import { formatDateTime, formatPatientName, shortId } from "@/lib/format";

export const metadata: Metadata = { title: "EKG-Analyse" };

/**
 * Page of the K1 module: what it does, whether the model is ready, how well
 * it did on data it never saw (external validation), and the newest analyses
 * of all patients. Analyses are made in the record (tab "EKG"), next to the
 * ECG and the cardiologist's original report.
 */
export default function EcgAnalysisPage() {
  return (
    <div className="space-y-3 p-4">
      <PageHeader
        title="EKG-Analyse (K1)"
        meta="12-Kanal-EKG: sechs Befunde mit Wahrscheinlichkeit, gemessener Rhythmus, Evidenz · KI-Modul, Forschungsprototyp"
      />
      <div className="grid gap-3 lg:grid-cols-[1fr_320px]">
        <Panel title="So funktioniert es">
          <ol className="list-decimal space-y-1.5 pl-5 text-[13px] leading-relaxed">
            <li>
              <Link href="/patients" className="text-accent hover:underline">
                Patient öffnen
              </Link>
              , Reiter <b>EKG</b>. Dort stehen die 12-Kanal-EKGs mit dem Originalbefund der Kardiologen.
            </li>
            <li>
              <b>EKG analysieren</b> klicken (nur Ärztinnen und Ärzte). Ein vortrainiertes Netz (Ribeiro et al. 2020)
              schätzt die Wahrscheinlichkeit von sechs Befunden: AV-Block I°, Rechts- und Linksschenkelblock,
              Sinusbradykardie, Vorhofflimmern, Sinustachykardie. Es läuft lokal auf der CPU.
            </li>
            <li>
              Daneben misst klassischer Code die Herzfrequenz und die RR-Abstände und weist auf Widersprüche hin (z. B.
              „Bradykardie“ bei gemessenen 72/min). Eine Heatmap auf dem EKG zeigt, welche Ableitungen und Sekunden das
              Ergebnis getragen haben.
            </li>
            <li>
              Die Analyse ist <b>vorläufig</b>, bis eine Ärztin oder ein Arzt sie prüft und <b>freigibt</b> oder
              verwirft. Sie ersetzt keine Befundung.
            </li>
          </ol>
        </Panel>
        <Suspense fallback={<Panel title="Modell"><p className="text-ink-3">Wird geprüft …</p></Panel>}>
          <ModelStatus />
        </Suspense>
      </div>
      <Suspense fallback={<RecordSkeleton rows={1} />}>
        <Validation />
      </Suspense>
      <Suspense fallback={<RecordSkeleton rows={1} />}>
        <RecentAnalyses />
      </Suspense>
    </div>
  );
}

async function ModelStatus() {
  const status = await getEcgModuleStatus();
  return (
    <Panel title="Modell">
      {status.status === "ready" ? (
        <div className="space-y-1 text-[13px]">
          <Badge tone="ok">Bereit</Badge>
          <p>
            {status.model} <span className="text-ink-3 font-mono text-[11.5px]">{status.model_version}</span>
          </p>
          <p className="text-ink-3 text-[12px]">
            Nat Commun 11, 1760 (2020); Gewichte CC BY 4.0. Trainiert auf EKGs aus Brasilien, nach ONNX umgewandelt;
            läuft lokal, keine Daten verlassen den Rechner. Eine Analyse dauert wenige Sekunden.
          </p>
        </div>
      ) : (
        <div className="space-y-1 text-[13px]">
          <Badge tone="warning">{status.status === "unreachable" ? "Modul nicht erreichbar" : "Modell nicht bereit"}</Badge>
          <p className="text-ink-3 text-[12px]">{status.detail}</p>
          <p className="text-ink-3 text-[12px]">
            Einmalig Modell laden und umwandeln: <code>docker compose --profile tools run --rm k1-model</code>
          </p>
        </div>
      )}
    </Panel>
  );
}

function MetricCell({ metric }: { metric: ValidationMetric }) {
  const { value, interval } = formatMetric(metric);
  return (
    <td className="tabular whitespace-nowrap text-right">
      {value}
      {interval && <div className="text-ink-3 text-[11px]">{interval}</div>}
    </td>
  );
}

async function Validation() {
  const status = await getEcgModuleStatus();
  const validation: EcgValidation | null = status.validation;
  if (!validation) return null;
  return (
    <Panel
      title="Externe Validierung"
      meta={`${validation.analysed.toLocaleString("de-DE")} EKGs aus PTB-XL, die das Modell nie gesehen hat`}
      flush
    >
      <table className="kis-table">
        <thead>
          <tr>
            <th>Befund</th>
            <th className="text-right">Fälle</th>
            <th className="text-right">Sensitivität</th>
            <th className="text-right">Spezifität</th>
            <th className="text-right">PPV</th>
            <th className="text-right">F1</th>
            <th className="text-right">AUROC</th>
            <th className="text-right">F1 laut Autoren</th>
          </tr>
        </thead>
        <tbody>
          {validation.findings.map((finding) => (
            <tr key={finding.code}>
              <td className="font-medium">{finding.label}</td>
              <td className="tabular text-right">{finding.positives}</td>
              <MetricCell metric={finding.sensitivity} />
              <MetricCell metric={finding.specificity} />
              <MetricCell metric={finding.ppv} />
              <MetricCell metric={finding.f1} />
              <MetricCell metric={finding.auroc} />
              <td className="tabular text-ink-3 text-right">
                {finding.f1_paper === null ? "–" : `${(finding.f1_paper * 100).toFixed(1).replace(".", ",")} %`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-ink-3 border-line border-t px-3 py-2 text-[12px] leading-relaxed">
        PTB-XL 1.0.3 (Deutschland, CC BY 4.0), Folds {validation.folds.join(" und ")}: von Kardiologen geprüfte Labels.
        Schwellen der Modellautoren; darunter das 95-%-Bootstrap-Intervall. PPV: Anteil richtiger unter den gemeldeten
        Befunden, hängt von der Häufigkeit ab. „F1 laut Autoren“: deren eigener Testdatensatz (827 EKGs aus Brasilien).
        Stand {validation.date}; Details in <code>modules/k1-ecg-analysis/EVALUATION.md</code>.
      </p>
    </Panel>
  );
}

async function RecentAnalyses() {
  const analyses = await getRecentEcgAnalyses();
  return (
    <Panel title="Zuletzt erstellte Analysen" meta={`${analyses.length}`} flush>
      {analyses.length === 0 ? (
        <Empty>Noch keine Analysen. Sie entstehen in der Patientenakte im Reiter „EKG“.</Empty>
      ) : (
        <table className="kis-table">
          <thead>
            <tr>
              <th>Erstellt</th>
              <th>Patient</th>
              <th>Über der Schwelle</th>
              <th className="text-right">Frequenz</th>
              <th>Status</th>
              <th>Angefordert / geprüft</th>
            </tr>
          </thead>
          <tbody>
            {analyses.map((analysis) => {
              const patient = analysis.patient;
              const positives = positiveLabels(analysis);
              const rate = analysis.rhythm?.heart_rate;
              return (
                <tr key={analysis.id}>
                  <td className="tabular whitespace-nowrap">{formatDateTime(analysis.created)}</td>
                  <td>
                    {patient ? (
                      <Link href={`/patients/${patient.id}/ecg`} className="text-accent font-medium hover:underline">
                        {formatPatientName(patient.family, patient.given, patient.name)}
                      </Link>
                    ) : (
                      "—"
                    )}
                    {patient && <div className="text-ink-3 text-[11.5px]">PID {shortId(patient.mrn ?? patient.id)}</div>}
                  </td>
                  <td>{positives.length ? positives.join(", ") : <span className="text-ink-3">keiner</span>}</td>
                  <td className="tabular whitespace-nowrap text-right">
                    {rate == null ? "—" : `${Math.round(rate)}/min`}
                  </td>
                  <td>
                    {analysis.status === "final" ? (
                      <Badge tone="ok">Freigegeben</Badge>
                    ) : (
                      <Badge tone="warning">Vorläufig</Badge>
                    )}
                  </td>
                  <td className="text-ink-3 text-[12px]">
                    {analysis.requested_by ?? "—"}
                    {analysis.released_by ? ` · geprüft: ${analysis.released_by}` : ""}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
