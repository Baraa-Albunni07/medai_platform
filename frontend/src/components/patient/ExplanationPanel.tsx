"use client";

import Link from "next/link";
import { useState, useTransition } from "react";

import { decideExplanation, explainReport, type ExplainResult } from "@/app/actions";
import { Can } from "@/components/auth/MeProvider";
import { PrinterIcon } from "@/components/icons";
import { Badge, Panel } from "@/components/ui";
import type { Explanation, ExplanationFact } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { LANGUAGES, languageOf } from "@/lib/languages";

const FLAG_TONE = { high: "warning", low: "warning", normal: "ok", none: "neutral" } as const;
const FLAG_SHORT = { high: "oberhalb", low: "unterhalb", normal: "im Bereich", none: "ohne Bewertung" } as const;

/**
 * P1 for one report: the button that asks the model, and the explanations
 * already made. Hovering or tapping a sentence highlights the values it relies
 * on (onHighlight gets their FHIR references, e.g. "Observation/123").
 */
export function ExplanationPanel({
  patientId,
  reportId,
  explanations,
  onHighlight,
}: {
  patientId: string;
  reportId: string;
  explanations: Explanation[];
  onHighlight: (sources: string[]) => void;
}) {
  const [pending, startTransition] = useTransition();
  const [result, setResult] = useState<ExplainResult | null>(null);
  const [language, setLanguage] = useState("de");

  function explain() {
    setResult(null);
    startTransition(async () => setResult(await explainReport(patientId, reportId, language)));
  }

  return (
    <Panel
      title="Erklärung für Patienten"
      meta="KI-Entwurf (MedGemma, lokal) · Ärztin oder Arzt prüft und gibt frei"
      action={
        <Can area="explanations">
          <div className="flex items-center gap-1.5">
            <label htmlFor={`lang-${reportId}`} className="sr-only">
              Sprache der Erklärung
            </label>
            <select
              id={`lang-${reportId}`}
              value={language}
              disabled={pending}
              onChange={(event) => setLanguage(event.target.value)}
              className="border-line bg-surface rounded-md border px-1.5 py-1 text-[12.5px]"
            >
              {LANGUAGES.map((lang) => (
                <option key={lang.code} value={lang.code}>
                  {lang.label}
                  {lang.code !== "de" ? ` (${lang.nameDe})` : ""}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={explain}
              disabled={pending}
              className="bg-accent rounded-md px-3 py-1 text-[12.5px] font-medium text-white disabled:opacity-60"
            >
              {pending ? "Wird erstellt …" : explanations.length ? "Neue Erklärung erstellen" : "Für Patienten erklären"}
            </button>
          </div>
        </Can>
      }
    >
      <div className="space-y-3">
        {pending && (
          <p role="status" className="border-accent/20 bg-accent-soft text-accent rounded-md border px-3 py-2 text-[12.5px]">
            Das Sprachmodell formuliert die Erklärung, danach wird jeder Satz geprüft
            {language !== "de" ? " und anschließend Satz für Satz übersetzt und erneut geprüft" : ""}. Das dauert meist
            einige Sekunden, beim ersten Aufruf nach einer Pause bis zu zwei Minuten (das Modell wird geladen).
          </p>
        )}
        {result?.error && (
          <div role="alert" className="border-critical/30 bg-critical-soft text-critical rounded-md border px-3 py-2 text-[12.5px]">
            <p className="font-medium">{result.error}</p>
            {result.problems && result.problems.length > 0 && (
              <ul className="mt-1 list-disc pl-5">
                {result.problems.map((problem) => (
                  <li key={problem}>{problem}</li>
                ))}
              </ul>
            )}
            <p className="mt-1">Es wurde nichts gespeichert.</p>
          </div>
        )}
        {explanations.length === 0 && !pending && !result?.error && (
          <p className="text-ink-3 text-[12.5px]">
            Noch keine Erklärung zu diesem Befund. Die KI formuliert die Werte in einfacher Sprache; ob ein Wert im
            Referenzbereich liegt, berechnet das System, nicht das Modell.
          </p>
        )}
        {explanations.map((explanation) => (
          <ExplanationCard key={explanation.id} patientId={patientId} explanation={explanation} onHighlight={onHighlight} />
        ))}
      </div>
    </Panel>
  );
}

function ExplanationCard({
  patientId,
  explanation,
  onHighlight,
}: {
  patientId: string;
  explanation: Explanation;
  onHighlight: (sources: string[]) => void;
}) {
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const facts = new Map(explanation.facts.map((fact) => [fact.id, fact]));
  const final = explanation.status === "final";
  const lang = languageOf(explanation.language);
  const translated = lang.code !== "de";

  const sourcesOf = (index: number) =>
    explanation.sentences[index].facts.map((id) => facts.get(id)?.source).filter((s): s is string => Boolean(s));

  function decide(decision: "release" | "discard") {
    if (decision === "discard" && !window.confirm("Erklärung verwerfen? Sie wird ausgeblendet, bleibt aber in der Historie.")) return;
    setError(null);
    startTransition(async () => {
      const result = await decideExplanation(patientId, explanation.id, decision);
      if (result.error) setError(result.error);
    });
  }

  return (
    <article className={`rounded-md border ${final ? "border-ok/40" : "border-warning/40"}`}>
      <header className="border-line flex flex-wrap items-center gap-2 border-b px-3 py-2">
        {final ? <Badge tone="ok">Freigegeben</Badge> : <Badge tone="warning">Vorläufig – nicht freigegeben</Badge>}
        <Badge tone={translated ? "accent" : "neutral"}>{lang.nameDe}</Badge>
        <span className="text-ink-3 text-[12px]">
          {formatDateTime(explanation.created)} · {explanation.model ?? "KI"}
          {explanation.requested_by ? ` · angefordert von ${explanation.requested_by}` : ""}
          {final && explanation.released_by ? ` · geprüft von ${explanation.released_by}, ${formatDateTime(explanation.released_at)}` : ""}
        </span>
        <div className="ml-auto flex items-center gap-1.5">
          {final ? (
            <Link
              href={`/patients/${patientId}/explanations/${explanation.id}/print`}
              className="border-line-strong text-ink-2 hover:bg-surface-2 flex items-center gap-1 rounded-md border px-2 py-0.5 text-[12px]"
            >
              <PrinterIcon className="size-3.5" />
              Für Patienten drucken
            </Link>
          ) : (
            <Can area="explanations">
              <button
                type="button"
                disabled={pending}
                onClick={() => decide("release")}
                className="bg-ok rounded-md px-2 py-0.5 text-[12px] font-medium text-white disabled:opacity-60"
              >
                Geprüft – freigeben
              </button>
            </Can>
          )}
          <Can area="explanations">
            <button
              type="button"
              disabled={pending}
              onClick={() => decide("discard")}
              className="border-line text-ink-3 hover:border-critical/40 hover:text-critical rounded-md border px-2 py-0.5 text-[12px] disabled:opacity-60"
            >
              Verwerfen
            </button>
          </Can>
        </div>
      </header>
      {error && <p role="alert" className="text-critical px-3 pt-2 text-[12px]">{error}</p>}
      {translated && (
        <p className="border-accent/20 bg-accent-soft text-accent mx-3 mt-2 rounded-md border px-2.5 py-1.5 text-[12px]">
          Übersetzung durch das Sprachmodell. Zahlen, Bewertungen und verbotene Inhalte wurden auch in der Übersetzung
          automatisch geprüft; den Wortlaut kann nur beurteilen, wer {lang.nameDe} liest. Unter jedem Satz steht das
          geprüfte deutsche Original.
        </p>
      )}
      <ol className="space-y-1 px-3 py-2" onMouseLeave={() => onHighlight(pinned === null ? [] : sourcesOf(pinned))}>
        {explanation.sentences.map((sentence, index) => {
          const cited = sentence.facts.map((id) => facts.get(id)).filter((f): f is ExplanationFact => Boolean(f));
          const system = sentence.origin === "system";
          return (
            <li key={index}>
              <button
                type="button"
                disabled={system}
                aria-pressed={pinned === index}
                onMouseEnter={() => !system && onHighlight(sourcesOf(index))}
                onFocus={() => !system && onHighlight(sourcesOf(index))}
                onClick={() => {
                  const next = pinned === index ? null : index;
                  setPinned(next);
                  onHighlight(next === null ? [] : sourcesOf(next));
                }}
                className={`w-full rounded px-2 py-1 text-left text-[13.5px] leading-snug ${
                  system ? "text-ink-2 italic" : pinned === index ? "bg-accent-soft" : "hover:bg-surface-2"
                }`}
              >
                <span dir={lang.rtl ? "rtl" : undefined} lang={lang.code} className={lang.rtl ? "block text-right" : undefined}>
                  {sentence.text}
                </span>
                {translated && sentence.text_de && (
                  <span lang="de" className="text-ink-3 mt-0.5 block text-[12px] not-italic">
                    Deutsch (geprüft): {sentence.text_de}
                  </span>
                )}
                {system ? (
                  <span className="text-ink-3 ml-1.5 text-[11px] not-italic">(feste Formulierung des Systems)</span>
                ) : (
                  <span className="mt-0.5 flex flex-wrap gap-1">
                    {cited.map((fact) => (
                      <span key={fact.id} className="text-ink-3 text-[11px]">
                        <Badge tone={FLAG_TONE[fact.flag]}>
                          {fact.name_de ?? fact.name}: {fact.value} · {FLAG_SHORT[fact.flag]}
                        </Badge>
                      </span>
                    ))}
                  </span>
                )}
              </button>
            </li>
          );
        })}
      </ol>
      <footer className="text-ink-3 border-line border-t px-3 py-1.5 text-[11px]">
        Jeder KI-Satz nennt die Werte, auf die er sich stützt; Zahlen, Bewertungen und Wortwahl wurden automatisch
        geprüft{explanation.removed_sentences ? ` (${explanation.removed_sentences} Satz/Sätze entfernt)` : ""}.
        Referenzbereiche: Demo-Werte{explanation.reference_source ? (
          <>
            {" "}(<a href={explanation.reference_source} className="hover:underline" target="_blank" rel="noreferrer">Quelle</a>)
          </>
        ) : null}
        . Forschungsprototyp, kein Medizinprodukt.
      </footer>
    </article>
  );
}
