"""Evaluation of the P1 report explainer on synthetic laboratory reports.

Runs the same pipeline as the service (facts -> model -> checks -> optional
translation), but stores nothing in FHIR. Run inside the module container,
next to the FHIR server and Ollama:

    docker compose cp modules/p1-report-explainer/eval p1-explainer:/app/
    docker compose exec -w /app p1-explainer python -m eval.run_eval /tmp/p1-eval.json

Sample (deterministic): for each panel type, the newest report of the first
patients (sorted by id) that have one: 10 basic metabolic panels, 8 blood
counts, 8 lipid panels, 4 comprehensive metabolic panels = 30 German
explanations; the first 5 of them are also translated into English, Turkish,
Arabic and Ukrainian (20 translations).

What it measures: accepted or rejected (with reasons), attempts, removed
sentences by reason, whether every value outside its range is explained,
duration, sentence length, and the Flesch reading ease for German (Amstad).
What it cannot measure: whether a free explanation is medically right or a
translated word is the right one; see the manual review in EVALUATION.md.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from datetime import UTC, datetime

import httpx

from app.config import get_settings
from app.explain import ExplanationRejectedError, explain, panel_title
from app.fhir import FhirClient
from app.languages import LANGUAGES
from app.llm import ModelUnavailableError, OllamaModel
from app.main import load_facts
from app.translate import translate

SAMPLE = {"51990-0": 10, "58410-2": 8, "57698-3": 8, "24323-8": 4}
TRANSLATED = 5
TARGETS = ["en", "tr", "ar", "uk"]

CATEGORIES = [
    ("number", ("Zahl", "Messwert", "neue Zahl")),
    ("flag", ("nennt einen Wert",)),
    ("diagnosis", ("Diagnose",)),
    ("advice", ("Empfehlung",)),
    ("source", ("Quelle",)),
    ("script", ("Schrift", "Ziffern", "nicht übersetzt")),
    ("missing", ("fehlt in der Übersetzung", "keine gültigen Sätze")),
    ("unexplained", ("wird aber nicht erklärt",)),
    ("format", ("JSON", "keine Sätze")),
]


def category(problem: str) -> str:
    for name, keys in CATEGORIES:
        if any(key in problem for key in keys):
            return name
    return "other"


VOWELS = re.compile(r"[aeiouyäöü]+", re.IGNORECASE)
WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+")


def flesch_amstad(sentences: list[str]) -> float | None:
    """German Flesch reading ease: 180 - words/sentence - 58.5 * syllables/word.
    Syllables are estimated as vowel groups. 60-70: plain language."""
    words = [w for s in sentences for w in WORD.findall(s)]
    if not sentences or not words:
        return None
    syllables = sum(max(1, len(VOWELS.findall(w))) for w in words)
    return round(180 - len(words) / len(sentences) - 58.5 * syllables / len(words), 1)


async def sample_reports(fhir: FhirClient, base: str) -> list[tuple[str, str, str]]:
    """(patient id, report id, panel code), deterministic."""
    chosen: list[tuple[str, str, str]] = []
    for code, count in SAMPLE.items():
        bundle = await fhir._get(
            f"{base}/DiagnosticReport",
            {"code": f"http://loinc.org|{code}", "_count": 500, "_elements": "subject,effective"},
        )
        newest: dict[str, tuple[str, str]] = {}
        for entry in bundle.get("entry", []):
            report = entry["resource"]
            pid = report["subject"]["reference"].removeprefix("Patient/")
            when = report.get("effectiveDateTime", "")
            if pid not in newest or when > newest[pid][1]:
                newest[pid] = (report["id"], when)
        for pid in sorted(newest)[:count]:
            chosen.append((pid, newest[pid][0], code))
    return chosen


async def with_retry(run, attempts: int = 3, pause_s: float = 30):
    """Technical errors of the model server (e.g. a restart under memory
    pressure) are retried after a pause; they are not counted as rejections."""
    for attempt in range(attempts):
        try:
            return await run()
        except ModelUnavailableError:
            if attempt == attempts - 1:
                raise
            print(f"model error, retrying in {pause_s:.0f} s", flush=True)
            await asyncio.sleep(pause_s)


async def main(out: str) -> None:
    settings = get_settings()
    results: dict = {
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "german": [],
        "translations": [],
    }
    async with httpx.AsyncClient(timeout=900) as http:
        fhir = FhirClient(settings.fhir_base_url, http)
        model = OllamaModel(settings.ollama_url, settings.model, http, 900)
        info = await model.info()
        results["model"] = {"name": info.name, "version": info.version}
        reports = await sample_reports(fhir, settings.fhir_base_url)
        explained = []
        for n, (pid, rid, code) in enumerate(reports, 1):
            facts, panel = await load_facts(fhir, pid, rid)
            abnormal = [f.id for f in facts.facts if f.flag in ("high", "low")]
            row = {"report": rid, "patient": pid, "panel": code, "values": len(facts.facts),
                   "abnormal": len(abnormal), "no_range": sum(f.flag == "none" for f in facts.facts)}  # fmt: skip
            started = time.monotonic()
            try:
                explanation = await with_retry(lambda f=facts, p=panel: explain(model, f, p))
            except ModelUnavailableError as err:
                row.update(
                    accepted=False, problems=[f"technischer Fehler: {err}"], categories=["error"]
                )
            except ExplanationRejectedError as err:
                row.update(
                    accepted=False,
                    problems=err.problems,
                    categories=[category(p) for p in err.problems],
                )
            else:
                model_sentences = [s.text for s in explanation.sentences if s.origin == "model"]
                covered = {fid for s in explanation.sentences for fid in s.sources}
                row.update(
                    accepted=True,
                    attempts=explanation.attempts,
                    sentences=len(model_sentences),
                    removed=[
                        {
                            "text": r.text,
                            "problems": r.problems,
                            "categories": sorted({category(p) for p in r.problems}),
                        }
                        for r in explanation.removed
                    ],  # fmt: skip
                    abnormal_explained=all(fid in covered for fid in abnormal),
                    words_per_sentence=round(
                        sum(len(WORD.findall(s)) for s in model_sentences)
                        / max(1, len(model_sentences)),
                        1,
                    ),
                    flesch_amstad=flesch_amstad(model_sentences),
                    text=[s.text for s in explanation.sentences],
                )
                explained.append((explanation, panel_title(facts, panel), rid))
            row["seconds"] = round(time.monotonic() - started, 1)
            results["german"].append(row)
            print(
                f"[{n}/{len(reports)}] {code} {rid}: {'ok' if row['accepted'] else 'REJECTED'} in {row['seconds']} s",
                flush=True,
            )

        for explanation, title, rid in explained[:TRANSLATED]:
            for code in TARGETS:
                started = time.monotonic()
                row = {"report": rid, "language": code}
                try:
                    translation = await with_retry(
                        lambda e=explanation, t=title, c=code: translate(model, e, t, LANGUAGES[c])
                    )
                except ModelUnavailableError as err:
                    row.update(
                        accepted=False,
                        problems=[f"technischer Fehler: {err}"],
                        categories=["error"],
                    )
                except ExplanationRejectedError as err:
                    row.update(
                        accepted=False,
                        problems=err.problems,
                        categories=[category(p) for p in err.problems],
                    )
                else:
                    row.update(
                        accepted=True,
                        attempts=translation.attempts,
                        sentences=sum(s.origin == "model" for s in translation.sentences),
                        removed=[
                            {
                                "text": r.text,
                                "problems": r.problems,
                                "categories": sorted({category(p) for p in r.problems}),
                            }
                            for r in translation.removed
                        ],  # fmt: skip
                        title=translation.title,
                        text=[{"text": s.text, "de": s.text_de} for s in translation.sentences],
                    )
                row["seconds"] = round(time.monotonic() - started, 1)
                results["translations"].append(row)
                print(
                    f"translation {code} {rid}: {'ok' if row['accepted'] else 'REJECTED'} in {row['seconds']} s",
                    flush=True,
                )
    results["finished"] = datetime.now(UTC).isoformat(timespec="seconds")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(results, handle, ensure_ascii=False, indent=1)
    print("written", out)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/p1-eval.json"))
