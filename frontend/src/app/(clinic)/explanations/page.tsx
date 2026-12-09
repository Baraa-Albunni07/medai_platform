import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { Badge, Empty, PageHeader, Panel } from "@/components/ui";
import { getExplainerStatus, getRecentExplanations } from "@/lib/api";
import { formatDateTime, formatPatientName, shortId } from "@/lib/format";
import { languageOf } from "@/lib/languages";

export const metadata: Metadata = { title: "Befund-Erklärer" };

/**
 * Page of the P1 module: what it does, whether the model is ready, and the
 * newest explanations of all patients. Explanations are made in the record
 * (tab "Befunde"), next to the report they explain.
 */
export default function ExplainerPage() {
  return (
    <div className="space-y-3 p-4">
      <PageHeader
        title="Befund-Erklärer (P1)"
        meta="Laborbefunde in einfacher Sprache für Patientinnen und Patienten · KI-Modul, Forschungsprototyp"
      />
      <div className="grid gap-3 lg:grid-cols-[1fr_320px]">
        <Panel title="So funktioniert es">
          <ol className="list-decimal space-y-1.5 pl-5 text-[13px] leading-relaxed">
            <li>
              <Link href="/patients" className="text-accent hover:underline">
                Patient öffnen
              </Link>
              , Reiter <b>Befunde</b>, einen Laborbefund wählen.
            </li>
            <li>
              Sprache wählen und <b>Für Patienten erklären</b> klicken (nur Ärztinnen und Ärzte).
            </li>
            <li>
              Das System berechnet für jeden Wert, ob er im Referenzbereich liegt. Das Sprachmodell (MedGemma, lokal auf
              diesem Rechner) formuliert nur. Jeder Satz wird geprüft: Zahlen, Bewertung, keine Diagnosen, keine
              Empfehlungen. Andere Sprachen werden aus dem geprüften Deutsch übersetzt und erneut geprüft.
            </li>
            <li>
              Die Erklärung ist <b>vorläufig</b>, bis eine Ärztin oder ein Arzt sie prüft und <b>freigibt</b>. Erst dann
              lässt sie sich für den Patienten ausdrucken.
            </li>
          </ol>
        </Panel>
        <Suspense fallback={<Panel title="Sprachmodell"><p className="text-ink-3">Wird geprüft …</p></Panel>}>
          <ModelStatus />
        </Suspense>
      </div>
      <Suspense fallback={<RecordSkeleton rows={1} />}>
        <RecentExplanations />
      </Suspense>
    </div>
  );
}

async function ModelStatus() {
  const status = await getExplainerStatus();
  return (
    <Panel title="Sprachmodell">
      {status.status === "ready" ? (
        <div className="space-y-1 text-[13px]">
          <Badge tone="ok">Bereit</Badge>
          <p>
            {status.model} <span className="text-ink-3 font-mono text-[11.5px]">{status.model_version}</span>
          </p>
          <p className="text-ink-3 text-[12px]">
            Läuft lokal über Ollama auf der Grafikkarte; keine Daten verlassen den Rechner. Der erste Aufruf nach einer
            Pause lädt das Modell (bis zu zwei Minuten).
          </p>
        </div>
      ) : (
        <div className="space-y-1 text-[13px]">
          <Badge tone="warning">{status.status === "unreachable" ? "Modul nicht erreichbar" : "Modell nicht bereit"}</Badge>
          <p className="text-ink-3 text-[12px]">{status.detail}</p>
          <p className="text-ink-3 text-[12px]">
            Start: <code>docker compose --profile ai up -d</code>, einmalig das Modell laden:{" "}
            <code>docker compose --profile ai run --rm ollama-pull</code>
          </p>
        </div>
      )}
    </Panel>
  );
}

async function RecentExplanations() {
  const explanations = await getRecentExplanations();
  return (
    <Panel title="Zuletzt erstellte Erklärungen" meta={`${explanations.length}`} flush>
      {explanations.length === 0 ? (
        <Empty>Noch keine Erklärungen. Sie entstehen in der Patientenakte im Reiter „Befunde“.</Empty>
      ) : (
        <table className="kis-table">
          <thead>
            <tr>
              <th>Erstellt</th>
              <th>Patient</th>
              <th>Befund</th>
              <th>Sprache</th>
              <th>Status</th>
              <th>Angefordert / geprüft</th>
            </tr>
          </thead>
          <tbody>
            {explanations.map((explanation) => {
              const patient = explanation.patient;
              const lang = languageOf(explanation.language);
              return (
                <tr key={explanation.id}>
                  <td className="tabular whitespace-nowrap">{formatDateTime(explanation.created)}</td>
                  <td>
                    {patient ? (
                      <Link href={`/patients/${patient.id}/reports`} className="text-accent font-medium hover:underline">
                        {formatPatientName(patient.family, patient.given, patient.name)}
                      </Link>
                    ) : (
                      "—"
                    )}
                    {patient && <div className="text-ink-3 text-[11.5px]">PID {shortId(patient.mrn ?? patient.id)}</div>}
                  </td>
                  <td>{explanation.title_de ?? explanation.title}</td>
                  <td>{lang.nameDe}</td>
                  <td>
                    {explanation.status === "final" ? (
                      <Badge tone="ok">Freigegeben</Badge>
                    ) : (
                      <Badge tone="warning">Vorläufig</Badge>
                    )}
                  </td>
                  <td className="text-ink-3 text-[12px]">
                    {explanation.requested_by ?? "—"}
                    {explanation.released_by ? ` · geprüft: ${explanation.released_by}` : ""}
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
