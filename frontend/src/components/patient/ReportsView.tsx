"use client";

import { useState } from "react";

import { ExplanationPanel } from "@/components/patient/ExplanationPanel";
import { Badge, Empty, Panel } from "@/components/ui";
import type { Explanation, Report } from "@/lib/api";
import { labName, reportName } from "@/lib/clinical";
import { formatDateTime, formatValue } from "@/lib/format";
import { unitLabel } from "@/lib/labels";

/**
 * Laboratory reports: the list on the left, the selected report's results on
 * the right, as the lab sent them (one panel per order), and below them the
 * P1 explanations for patients. The cumulative view across all dates is the
 * Labor tab.
 */
export function ReportsView({
  patientId,
  reports,
  explanations,
}: {
  patientId: string;
  reports: Report[];
  explanations: Explanation[];
}) {
  const [selectedId, setSelectedId] = useState(reports[0]?.id ?? null);
  const [highlighted, setHighlighted] = useState<string[]>([]);
  const selected = reports.find((r) => r.id === selectedId) ?? reports[0];
  const byReport = (id: string) => explanations.filter((e) => e.report_id === id);

  return (
    <div className="space-y-3">
      <h2 className="text-[15px] font-semibold">
        Laborbefunde <span className="text-ink-3 font-normal">({reports.length})</span>
      </h2>
      {!selected ? (
        <Panel title="Befunde">
          <Empty>Keine Laborbefunde vorhanden.</Empty>
        </Panel>
      ) : (
        <div className="grid gap-3 lg:grid-cols-[340px_1fr]">
          <Panel title="Befunde" flush>
            <ul className="divide-line max-h-[640px] divide-y overflow-y-auto">
              {reports.map((report) => (
                <li key={report.id}>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedId(report.id);
                      setHighlighted([]);
                    }}
                    aria-pressed={report.id === selected.id}
                    className={`w-full px-3 py-2 text-left ${report.id === selected.id ? "bg-accent-soft shadow-[inset_3px_0_0_var(--accent)]" : "hover:bg-surface-2"}`}
                  >
                    <div className="truncate font-medium">{reportName(report)}</div>
                    <div className="text-ink-3 tabular flex items-center gap-1.5 text-[12px]">
                      {formatDateTime(report.effective)} · {report.results.length} Werte
                      <ExplanationBadge explanations={byReport(report.id)} />
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </Panel>
          <div className="space-y-3">
          <Panel
            title={reportName(selected)}
            meta={`${formatDateTime(selected.effective)}${selected.performer ? ` · ${selected.performer}` : ""}`}
            flush
          >
            {selected.results.length === 0 ? (
              <Empty>Keine Einzelwerte hinterlegt.</Empty>
            ) : (
              <table className="kis-table">
                <thead>
                  <tr>
                    <th>Parameter</th>
                    <th className="text-right">Wert</th>
                    <th>Einheit</th>
                    <th>LOINC</th>
                  </tr>
                </thead>
                <tbody>
                  {selected.results.map((result) => (
                    <tr
                      key={result.observation_id}
                      className={
                        highlighted.includes(`Observation/${result.observation_id}`)
                          ? "[&>td]:bg-accent-soft [&>td:first-child]:shadow-[inset_3px_0_0_var(--accent)]"
                          : undefined
                      }
                    >
                      <td>{labName(result)}</td>
                      <td className="tabular text-right font-medium">
                        {result.value !== null ? formatValue(result.value) : (result.value_text ?? "—")}
                      </td>
                      <td className="text-ink-3">{result.unit ? unitLabel(result.unit) : ""}</td>
                      <td className="text-ink-3 font-mono text-[11.5px]">{result.code.code}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Panel>
          <ExplanationPanel
            patientId={patientId}
            reportId={selected.id}
            explanations={byReport(selected.id)}
            onHighlight={setHighlighted}
          />
          </div>
        </div>
      )}
    </div>
  );
}

function ExplanationBadge({ explanations }: { explanations: Explanation[] }) {
  if (explanations.length === 0) return null;
  return explanations.some((e) => e.status === "final") ? (
    <Badge tone="ok">Erklärung</Badge>
  ) : (
    <Badge tone="warning">Entwurf</Badge>
  );
}
