"use client";

import { createContext, useContext, useState, useTransition } from "react";

import { analyseEcg, decideEcgAnalysis } from "@/app/actions";
import { Can } from "@/components/auth/MeProvider";
import { Badge, Panel } from "@/components/ui";
import type { EcgAnalysis, EcgAnalysisFinding } from "@/lib/api";
import {
  evidenceCells,
  evidenceOpacity,
  evidenceScale,
  HEIGHT_MM,
  rPeakMarks,
  WIDTH_MM,
} from "@/lib/ecg";
import { bradycardiaNote, defaultFinding, formatPercent, formatPoints, isReleased, topLeads } from "@/lib/ecgAnalysis";
import { formatDateTime } from "@/lib/format";

// K1 on the ECG page. The chart itself is rendered on the server (it carries
// all samples); only the overlay and the panel run in the browser and share
// which analysis and finding are highlighted.

const EVIDENCE_FILL = "#6d28d9"; // on the always-white ECG paper (see --evidence)

type Selection = { analysisId: string; code: string } | null;

const SelectionContext = createContext<{
  analyses: EcgAnalysis[];
  selection: Selection;
  select: (selection: Selection) => void;
}>({ analyses: [], selection: null, select: () => {} });

function initialSelection(analyses: EcgAnalysis[]): Selection {
  const latest = analyses[0];
  const code = latest ? defaultFinding(latest.findings) : null;
  return latest && code ? { analysisId: latest.id, code } : null;
}

/** Wraps chart and panel of one ECG. Remount it (key) when a new analysis arrives. */
export function EcgAnalysisProvider({ analyses, children }: { analyses: EcgAnalysis[]; children: React.ReactNode }) {
  const [selection, select] = useState<Selection>(() => initialSelection(analyses));
  return <SelectionContext.Provider value={{ analyses, selection, select }}>{children}</SelectionContext.Provider>;
}

function useSelected() {
  const { analyses, selection } = useContext(SelectionContext);
  const analysis = analyses.find((a) => a.id === selection?.analysisId);
  const finding = analysis?.findings.find((f) => f.code === selection?.code);
  const evidence = analysis?.evidence.find((e) => e.code === selection?.code);
  return { analysis, finding, evidence };
}

/** Evidence heatmap and R-peak marks, laid exactly over the chart (same viewBox). */
export function EcgEvidenceOverlay() {
  const { analysis, finding, evidence } = useSelected();
  if (!analysis) return null;
  const scale = evidence ? evidenceScale(evidence) : 0;
  const cells = evidence ? evidenceCells(evidence) : [];
  return (
    <svg
      viewBox={`0 0 ${WIDTH_MM} ${HEIGHT_MM}`}
      className="pointer-events-none absolute inset-0 h-full w-full mix-blend-multiply"
      aria-hidden="true"
    >
      {cells.map((cell, i) => {
        const opacity = evidenceOpacity(cell.value, scale);
        if (opacity === 0) return null;
        return (
          <rect
            key={i}
            x={cell.x}
            y={cell.y}
            width={cell.width}
            height={cell.height}
            fill={EVIDENCE_FILL}
            fillOpacity={opacity}
            className="pointer-events-auto"
          >
            <title>
              {`${cell.lead}, ${cell.from}–${cell.to} s: ohne diesen Abschnitt ${formatPoints(cell.value)} für ${finding?.label ?? ""}`}
            </title>
          </rect>
        );
      })}
      {analysis.rhythm && <path d={rPeakMarks(analysis.rhythm.r_peaks)} fill="#111" />}
    </svg>
  );
}

/** Caption under the chart: what the colour and the marks mean. */
export function EcgEvidenceLegend() {
  const { analysis, finding, evidence } = useSelected();
  if (!analysis || !finding) return null;
  const scale = evidence ? evidenceScale(evidence) : 0;
  return (
    <p className="text-ink-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
      <span className="flex items-center gap-1.5">
        <span className="inline-block h-3 w-8 rounded-sm" style={{ background: "linear-gradient(90deg, #ffffff, #6d28d980)" }} />
        Violett: Abschnitte, ohne die das Modell <strong className="font-semibold">{finding.label}</strong> für weniger
        wahrscheinlich hält
        {scale >= 0.005 ? ` (stärkster Abschnitt ${formatPoints(scale)})` : " (kein Abschnitt fällt ins Gewicht)"}
      </span>
      {analysis.rhythm && analysis.rhythm.beats > 0 && <span>▼ gemessene R-Zacken (Rhythmusstreifen)</span>}
    </p>
  );
}

export function EcgAnalysisPanel({ patientId, ecgId }: { patientId: string; ecgId: string }) {
  const { analyses } = useContext(SelectionContext);
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function analyse() {
    setError(null);
    startTransition(async () => {
      const result = await analyseEcg(patientId, ecgId);
      if (result.error) setError(result.error);
    });
  }

  return (
    <Panel
      title="KI-Analyse"
      meta="Ribeiro et al. 2020 · vorläufig, bis eine Ärztin oder ein Arzt freigibt"
      action={
        <Can area="ecg-analyses">
          <button
            type="button"
            onClick={analyse}
            disabled={pending}
            className="bg-accent rounded-md px-3 py-1 text-[12.5px] font-medium text-white disabled:opacity-60"
          >
            {pending ? "Wird analysiert …" : analyses.length ? "Erneut analysieren" : "EKG analysieren"}
          </button>
        </Can>
      }
    >
      <div className="space-y-3">
        {pending && (
          <p role="status" className="border-accent/20 bg-accent-soft text-accent rounded-md border px-3 py-2 text-[12.5px]">
            Das Modell bewertet das EKG; das System misst die Herzfrequenz und blendet für die Begründung nacheinander
            jede Ableitung und jede Sekunde aus (gut 130 Durchläufe). Das dauert einige Sekunden.
          </p>
        )}
        {error && (
          <div role="alert" className="border-critical/30 bg-critical-soft text-critical rounded-md border px-3 py-2 text-[12.5px]">
            <p className="font-medium">{error}</p>
            <p className="mt-1">Es wurde nichts gespeichert.</p>
          </div>
        )}
        {analyses.length === 0 && !pending && !error && (
          <p className="text-ink-3 text-[12.5px]">
            Noch keine KI-Analyse. Das Modell schätzt die Wahrscheinlichkeit von sechs Befunden (AV-Block I°, Rechts- und
            Linksschenkelblock, Sinusbradykardie, Vorhofflimmern, Sinustachykardie); die Herzfrequenz misst das System
            selbst.
          </p>
        )}
        {analyses.map((analysis) => (
          <AnalysisCard key={analysis.id} patientId={patientId} analysis={analysis} />
        ))}
      </div>
    </Panel>
  );
}

function AnalysisCard({ patientId, analysis }: { patientId: string; analysis: EcgAnalysis }) {
  const { selection, select } = useContext(SelectionContext);
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const final = isReleased(analysis);
  const selectedCode = selection?.analysisId === analysis.id ? selection.code : null;
  const selectedFinding = analysis.findings.find((f) => f.code === selectedCode);
  const evidence = analysis.evidence.find((e) => e.code === selectedCode);
  const rhythm = analysis.rhythm;
  const slowNote = bradycardiaNote(analysis);

  function decide(decision: "release" | "discard") {
    if (decision === "discard" && !window.confirm("KI-Analyse verwerfen? Sie wird ausgeblendet, bleibt aber in der Historie.")) return;
    setError(null);
    startTransition(async () => {
      const result = await decideEcgAnalysis(patientId, analysis.id, decision);
      if (result.error) setError(result.error);
    });
  }

  return (
    <article className={`rounded-md border ${final ? "border-ok/40" : "border-warning/40"}`}>
      <header className="border-line flex flex-wrap items-center gap-2 border-b px-3 py-2">
        {final ? <Badge tone="ok">Freigegeben</Badge> : <Badge tone="warning">Vorläufig – nicht freigegeben</Badge>}
        <span className="text-ink-3 text-[12px]">
          {formatDateTime(analysis.created)}
          {analysis.requested_by ? ` · angefordert von ${analysis.requested_by}` : ""}
          {final && analysis.released_by ? ` · geprüft von ${analysis.released_by}, ${formatDateTime(analysis.released_at)}` : ""}
        </span>
        <Can area="ecg-analyses">
          <div className="ml-auto flex items-center gap-1.5">
            {!final && (
              <button
                type="button"
                disabled={pending}
                onClick={() => decide("release")}
                className="bg-ok rounded-md px-2 py-0.5 text-[12px] font-medium text-white disabled:opacity-60"
              >
                Geprüft – freigeben
              </button>
            )}
            <button
              type="button"
              disabled={pending}
              onClick={() => decide("discard")}
              className="border-line text-ink-3 hover:border-critical/40 hover:text-critical rounded-md border px-2 py-0.5 text-[12px] disabled:opacity-60"
            >
              Verwerfen
            </button>
          </div>
        </Can>
      </header>
      {error && (
        <p role="alert" className="text-critical px-3 pt-2 text-[12px]">
          {error}
        </p>
      )}

      <div className="grid gap-4 px-3 py-3 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <section aria-label="Befunde des Modells">
          <h3 className="text-ink-3 mb-1.5 text-[11px] font-medium uppercase tracking-wide">
            Wahrscheinlichkeit je Befund · Strich = Schwelle der Modellautoren
          </h3>
          <ul className="space-y-0.5">
            {analysis.findings.map((finding) => (
              <li key={finding.code}>
                <FindingRow
                  finding={finding}
                  selected={finding.code === selectedCode}
                  onSelect={() => select({ analysisId: analysis.id, code: finding.code })}
                />
              </li>
            ))}
          </ul>
          <p className="text-ink-3 mt-1.5 text-[11px]">
            Befund anklicken: Die EKG-Kurve oben zeigt, worauf das Modell dabei reagiert hat.
          </p>
        </section>

        <div className="space-y-3">
          <section aria-label="Vom System gemessen" className="border-line rounded-md border px-3 py-2">
            <h3 className="text-ink-3 text-[11px] font-medium uppercase tracking-wide">Gemessen (Code, nicht KI)</h3>
            {rhythm?.heart_rate != null ? (
              <p className="mt-0.5 text-[13px]">
                <span className="tabular text-[18px] font-semibold">{Math.round(rhythm.heart_rate)}</span>/min
                <span className="text-ink-3">
                  {" "}
                  · {rhythm.beats} R-Zacken
                  {rhythm.rr_variation != null ? ` · RR-Variation ${formatPercent(rhythm.rr_variation, 1)}` : ""}
                </span>
              </p>
            ) : (
              <p className="text-ink-3 mt-0.5 text-[13px]">Herzfrequenz nicht messbar.</p>
            )}
            {slowNote && <p className="text-ink-3 mt-1 text-[11.5px]">{slowNote}</p>}
          </section>

          {analysis.hints.length > 0 && (
            <section aria-label="Hinweise" className="border-warning/30 bg-warning-soft text-warning rounded-md border px-3 py-2 text-[12.5px]">
              <h3 className="text-[11px] font-medium uppercase tracking-wide">Modell und Messung widersprechen sich</h3>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {analysis.hints.map((hint) => (
                  <li key={hint}>{hint}</li>
                ))}
              </ul>
            </section>
          )}

          {selectedFinding && (
            <section aria-label="Wichtigste Ableitungen">
              <h3 className="text-ink-3 mb-1 text-[11px] font-medium uppercase tracking-wide">
                {selectedFinding.label} ({formatPercent(selectedFinding.probability)}): so viel sinkt die Wahrscheinlichkeit ohne die Ableitung
              </h3>
              <LeadBars evidence={evidence} probability={selectedFinding.probability} />
            </section>
          )}
        </div>
      </div>

      <footer className="text-ink-3 border-line space-y-0.5 border-t px-3 py-1.5 text-[11px]">
        <p>
          Modell: {analysis.model ?? "KI"}
          {analysis.model_citation ? `, ${analysis.model_citation}` : ""}
          {analysis.model_weights ? (
            <>
              {" "}
              (
              <a href={analysis.model_weights} className="hover:underline" target="_blank" rel="noreferrer">
                Gewichte
              </a>
              )
            </>
          ) : null}
          {analysis.model_version ? ` · Version ${analysis.model_version}` : ""}. Trainiert an brasilianischen EKGs, nie
          an PTB-XL.
        </p>
        <p>
          Die Einfärbung zeigt, worauf das Modell reagiert hat, nicht warum ein Befund medizinisch vorliegt.
          Forschungsprototyp, kein Medizinprodukt.
        </p>
      </footer>
    </article>
  );
}

function FindingRow({
  finding,
  selected,
  onSelect,
}: {
  finding: EcgAnalysisFinding;
  selected: boolean;
  onSelect: () => void;
}) {
  const width = `${Math.min(100, finding.probability * 100)}%`;
  const mark = `${Math.min(100, finding.threshold * 100)}%`;
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onSelect}
      className={`grid w-full grid-cols-[9.5rem_minmax(0,1fr)_3.2rem_6.5rem] items-center gap-2 rounded px-1.5 py-1 text-left text-[12.5px] ${
        selected ? "bg-accent-soft" : "hover:bg-surface-2"
      }`}
    >
      <span className={finding.positive ? "font-semibold" : ""}>{finding.label}</span>
      <span className="bg-surface-2 border-line relative h-2.5 rounded-sm border" aria-hidden="true">
        <span
          className={`absolute inset-y-0 left-0 rounded-sm ${finding.positive ? "bg-accent" : "bg-ink-3/50"}`}
          style={{ width }}
        />
        <span className="bg-ink absolute -inset-y-1 w-0.5" style={{ left: mark }} />
      </span>
      <span className="tabular text-right">{formatPercent(finding.probability)}</span>
      <span className="text-[11px]">
        {finding.positive ? (
          <Badge tone="accent">über Schwelle</Badge>
        ) : (
          <span className="text-ink-3">Schwelle {formatPercent(finding.threshold, 1)}</span>
        )}
      </span>
    </button>
  );
}

/** Bar length = share of the finding's probability that disappears without
    the lead (a drop cannot exceed the probability), so small effects stay short. */
function LeadBars({
  evidence,
  probability,
}: {
  evidence: EcgAnalysis["evidence"][number] | undefined;
  probability: number;
}) {
  const leads = topLeads(evidence);
  if (leads.length === 0) {
    return <p className="text-ink-3 text-[12px]">Keine einzelne Ableitung fällt ins Gewicht.</p>;
  }
  const full = Math.max(probability, leads[0].drop, 1e-6);
  return (
    <ul className="space-y-1">
      {leads.map((lead) => (
        <li key={lead.lead} className="grid grid-cols-[2.5rem_minmax(0,1fr)_4rem] items-center gap-2 text-[12.5px]">
          <span className="font-medium">{lead.lead}</span>
          <span className="bg-surface-2 h-2 rounded-sm" aria-hidden="true">
            <span className="bg-evidence block h-full rounded-sm" style={{ width: `${(lead.drop / full) * 100}%` }} />
          </span>
          <span className="tabular text-ink-2 text-right">{formatPoints(lead.drop)}</span>
        </li>
      ))}
    </ul>
  );
}
