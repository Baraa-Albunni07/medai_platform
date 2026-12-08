import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PrintButton } from "@/components/PrintButton";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { getExplanations, getPatient } from "@/lib/api";
import { formatDate, formatDateTime, formatPatientName } from "@/lib/format";
import { orNotFound } from "@/lib/load";

export const metadata: Metadata = { title: "Erklärung für Patienten" };

const FLAG_PLAIN = {
  high: "höher als der Referenzbereich",
  low: "niedriger als der Referenzbereich",
  normal: "im Referenzbereich",
  none: "keine Bewertung",
} as const;

export default function ExplanationPrintPage({ params }: PageProps<"/patients/[id]/explanations/[eid]/print">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <PatientHandout params={params} />
    </Suspense>
  );
}

/**
 * Handout for the patient: only a released explanation, in plain language,
 * with the values it is about and who checked it. No clinical jargon, no
 * internal ids.
 */
async function PatientHandout({ params }: Pick<PageProps<"/patients/[id]/explanations/[eid]/print">, "params">) {
  const { id, eid } = await params;
  const [patient, explanations] = await orNotFound(Promise.all([getPatient(id), getExplanations(id)]));
  const explanation = explanations.find((e) => e.id === eid);
  if (!explanation) notFound();
  const name = formatPatientName(patient.family, patient.given, patient.name);
  const back = `/patients/${id}/reports`;

  if (explanation.status !== "final") {
    return (
      <div className="mx-auto max-w-xl space-y-2">
        <p role="alert" className="border-warning/30 bg-warning-soft text-warning rounded-md border px-3 py-2">
          Diese Erklärung ist noch nicht freigegeben. Sie kann erst ausgedruckt werden, wenn eine Ärztin oder ein Arzt sie
          geprüft hat.
        </p>
        <Link href={back} className="text-accent hover:underline">
          Zurück zu den Befunden
        </Link>
      </div>
    );
  }

  const values = explanation.facts.filter((fact) => fact.flag !== "none");
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between print:hidden">
        <p className="text-ink-3">
          Vorschau des Ausdrucks für den Patienten.{" "}
          <Link href={back} className="text-accent hover:underline">
            Zurück zu den Befunden
          </Link>
        </p>
        <PrintButton />
      </div>
      <article
        data-print-summary
        className="bg-surface border-line mx-auto max-w-[210mm] rounded-md border p-8 text-[14px] leading-relaxed print:max-w-none print:rounded-none print:border-0 print:p-0"
      >
        <header className="border-b-2 border-black pb-2">
          <div className="text-[11px] uppercase tracking-wider text-black/60">Ihr Laborbefund, einfach erklärt</div>
          <h1 className="text-[20px] font-semibold">{explanation.title}</h1>
          <div className="text-[12.5px] text-black/70">
            für {name}, geb. {formatDate(patient.birth_date)}
          </div>
        </header>

        <div className="mt-4 space-y-2">
          {explanation.sentences.map((sentence, index) => (
            <p key={index} className={sentence.origin === "system" && index > 0 ? "font-medium" : undefined}>
              {sentence.text}
            </p>
          ))}
        </div>

        {values.length > 0 && (
          <>
            <h2 className="mb-1 mt-5 border-b border-black/20 pb-0.5 text-[13px] font-semibold">Ihre Werte</h2>
            <table className="w-full border-collapse text-left text-[13px] [&_td]:border-b [&_td]:border-black/10 [&_td]:py-1 [&_td]:pr-3 [&_th]:py-1 [&_th]:pr-3 [&_th]:text-[11.5px] [&_th]:font-semibold">
              <thead>
                <tr>
                  <th>Wert</th>
                  <th>Ihr Ergebnis</th>
                  <th>Referenzbereich</th>
                  <th>Einordnung</th>
                </tr>
              </thead>
              <tbody>
                {values.map((fact) => (
                  <tr key={fact.id}>
                    <td>{fact.name}</td>
                    <td className="tabular">{fact.value}</td>
                    <td className="tabular">{fact.reference_range ?? "—"}</td>
                    <td className={fact.flag === "normal" ? undefined : "font-semibold"}>{FLAG_PLAIN[fact.flag]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-1 text-[11.5px] text-black/60">
              Jedes Labor nutzt eigene Referenzbereiche. Ein Wert außerhalb des Bereichs bedeutet nicht automatisch, dass
              etwas nicht in Ordnung ist.
            </p>
          </>
        )}

        <footer className="mt-6 border-t border-black/20 pt-2 text-[11.5px] text-black/70">
          Diese Erklärung wurde mit Hilfe eines KI-Sprachmodells ({explanation.model ?? "KI"}) in einfacher Sprache
          formuliert und von {explanation.released_by ?? "einer Ärztin oder einem Arzt"} am{" "}
          {formatDateTime(explanation.released_at)} geprüft und freigegeben. Sie ersetzt nicht das Gespräch mit Ihrer
          Ärztin oder Ihrem Arzt.
          <br />
          MedAI · Forschungsprototyp mit synthetischen Daten, kein Medizinprodukt.
        </footer>
      </article>
    </div>
  );
}
