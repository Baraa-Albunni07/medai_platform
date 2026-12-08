import { connection } from "next/server";
import { Suspense } from "react";

import { MyName } from "@/components/auth/MeProvider";
import { PrintButton } from "@/components/PrintButton";
import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { getAllergies, getConditions, getLabs, getMedications, getPatient, getVitals } from "@/lib/api";
import { findSeries, labName, VITAL, vitalName } from "@/lib/clinical";
import { formatDate, formatDateTime, formatPatientName, formatValue, shortId, withoutSemanticTag } from "@/lib/format";
import { groupByCode, groupByDrug, isNonDisease } from "@/lib/grouping";
import { allergyCategoryLabel, criticalityLabel, genderLabel, unitLabel } from "@/lib/labels";
import { orNotFound } from "@/lib/load";

export default function PrintPage({ params }: PageProps<"/patients/[id]/print">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <PrintSummary params={params} />
    </Suspense>
  );
}

const KEY_LABS = ["4548-4", "2339-0", "2345-7", "38483-4", "2160-0", "33914-3", "6298-4", "2823-3", "18262-6", "718-7", "6690-2"];
const VITALS = [VITAL.heartRate, VITAL.respiratoryRate, VITAL.temperature, VITAL.oxygenSaturation, VITAL.weight, VITAL.height, VITAL.bmi];

/**
 * One-page patient summary for printing or saving as PDF: identity,
 * allergies, active diagnoses, medication plan, latest vital signs and labs.
 */
async function PrintSummary({ params }: Pick<PageProps<"/patients/[id]/print">, "params">) {
  const { id } = await params;
  const [patient, allergies, conditions, medications, vitals, labs] = await orNotFound(
    Promise.all([getPatient(id), getAllergies(id), getConditions(id), getMedications(id), getVitals(id), getLabs(id)]),
  );
  await connection(); // "created at" must be the time of the request, not of the build
  const createdAt = new Date().toISOString();

  const name = formatPatientName(patient.family, patient.given, patient.name);
  const activeAllergies = allergies.filter((a) => a.clinical_status !== "inactive" && a.clinical_status !== "resolved");
  const diagnoses = groupByCode(conditions.filter((c) => !isNonDisease(c))).filter((g) => g.active);
  const plan = groupByDrug(medications).filter((g) => g.active);
  const sys = findSeries(vitals, VITAL.systolic);
  const dia = findSeries(vitals, VITAL.diastolic);
  const vitalRows = VITALS.map((code) => findSeries(vitals, code)).filter((s) => s !== undefined);
  const labRows = KEY_LABS.map((code) => findSeries(labs, code)).filter((s) => s !== undefined);
  const address = patient.address
    ? [patient.address.line.join(", "), [patient.address.postal_code, patient.address.city].filter(Boolean).join(" ")]
        .filter(Boolean)
        .join(", ")
    : "—";

  const h2 = "mb-1 mt-4 border-b border-black/20 pb-0.5 text-[13px] font-semibold uppercase tracking-wide";
  const table = "w-full border-collapse text-left [&_td]:border-b [&_td]:border-black/10 [&_td]:py-1 [&_td]:pr-3 [&_th]:py-1 [&_th]:pr-3 [&_th]:text-[11px] [&_th]:font-semibold [&_th]:uppercase";

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between print:hidden">
        <p className="text-ink-3">Vorschau der Druckansicht. Im Druckdialog lässt sich auch „Als PDF speichern“ wählen.</p>
        <PrintButton />
      </div>

      <article data-print-summary className="bg-surface border-line mx-auto max-w-[210mm] rounded-md border p-8 print:max-w-none print:rounded-none print:border-0 print:p-0">
        <header className="flex items-start justify-between border-b-2 border-black pb-2">
          <div>
            <div className="text-[11px] uppercase tracking-wider text-black/60">MedAI · Patientenübersicht</div>
            <h1 className="text-[20px] font-semibold">{name}</h1>
            <div className="tabular text-[12px]">
              geb. {formatDate(patient.birth_date)} · {genderLabel(patient.gender)}
              {patient.age !== null && ` · ${patient.age} Jahre`} · PID {shortId(patient.mrn ?? patient.id)}
            </div>
            <div className="text-[12px] text-black/70">{address}</div>
          </div>
          <div className="tabular text-right text-[11px] text-black/70">
            Stand: {formatDateTime(createdAt)}
            <br />
            Erstellt von: <MyName />
          </div>
        </header>

        <h2 className={h2}>Allergien und Unverträglichkeiten</h2>
        {activeAllergies.length === 0 ? (
          <p>Keine bekannten Allergien.</p>
        ) : (
          <table className={table}>
            <thead>
              <tr>
                <th>Substanz</th>
                <th>Kategorie</th>
                <th>Kritikalität</th>
                <th>Reaktion</th>
              </tr>
            </thead>
            <tbody>
              {activeAllergies.map((a) => (
                <tr key={a.id}>
                  <td className="font-semibold">⚠ {withoutSemanticTag(a.display)}</td>
                  <td>{a.categories.map(allergyCategoryLabel).join(", ") || "—"}</td>
                  <td>{criticalityLabel(a.criticality)}</td>
                  <td>{a.reactions.map(withoutSemanticTag).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <h2 className={h2}>Aktive Diagnosen</h2>
        {diagnoses.length === 0 ? (
          <p>Keine aktiven Diagnosen.</p>
        ) : (
          <table className={table}>
            <thead>
              <tr>
                <th>Diagnose</th>
                <th>SNOMED CT</th>
                <th>seit</th>
              </tr>
            </thead>
            <tbody>
              {diagnoses.map((g) => (
                <tr key={g.latest.id}>
                  <td>{g.display}</td>
                  <td className="font-mono text-[11px]">{g.latest.code.code ?? "—"}</td>
                  <td className="tabular">{formatDate(g.firstOnset)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <h2 className={h2}>Medikationsplan (aktuelle Verordnungen)</h2>
        {plan.length === 0 ? (
          <p>Keine aktive Medikation.</p>
        ) : (
          <table className={table}>
            <thead>
              <tr>
                <th>Präparat</th>
                <th>Dosierung</th>
                <th>Indikation</th>
                <th>seit</th>
                <th>Verordnet von</th>
              </tr>
            </thead>
            <tbody>
              {plan.map((g) => (
                <tr key={g.latest.id}>
                  <td>{g.display}</td>
                  <td>{g.latest.dosage ?? "—"}</td>
                  <td>{g.latest.reason ? withoutSemanticTag(g.latest.reason) : "—"}</td>
                  <td className="tabular">{formatDate(g.firstOrdered)}</td>
                  <td>{g.latest.requester ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <div className="grid grid-cols-2 gap-6">
          <div>
            <h2 className={h2}>Letzte Vitalwerte</h2>
            <table className={table}>
              <tbody>
                {sys && dia && (
                  <tr>
                    <td>Blutdruck</td>
                    <td className="tabular text-right font-semibold">
                      {formatValue(sys.latest.value)}/{formatValue(dia.latest.value)} mmHg
                    </td>
                    <td className="tabular text-right text-black/60">{formatDate(sys.latest.date)}</td>
                  </tr>
                )}
                {vitalRows.map((s) => (
                  <tr key={s.code.code}>
                    <td>{vitalName(s)}</td>
                    <td className="tabular text-right font-semibold">
                      {formatValue(s.latest.value)} {unitLabel(s.unit)}
                    </td>
                    <td className="tabular text-right text-black/60">{formatDate(s.latest.date)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div>
            <h2 className={h2}>Ausgewählte Laborwerte</h2>
            {labRows.length === 0 ? (
              <p>Keine Laborwerte.</p>
            ) : (
              <table className={table}>
                <tbody>
                  {labRows.map((s) => (
                    <tr key={s.code.code}>
                      <td>{labName(s)}</td>
                      <td className="tabular text-right font-semibold">
                        {formatValue(s.latest.value)} {unitLabel(s.unit)}
                      </td>
                      <td className="tabular text-right text-black/60">{formatDate(s.latest.date)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <footer className="mt-6 border-t border-black/20 pt-2 text-[10px] text-black/60">
          Forschungsprototyp mit synthetischen Daten (Synthea). Kein Medizinprodukt, nicht für Diagnose oder Therapie.
          Werte ohne Referenzbereiche; maßgeblich ist die vollständige Akte.
        </footer>
      </article>
    </div>
  );
}
