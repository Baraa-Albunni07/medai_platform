"""Translations of a checked German explanation.

The model translates the German sentences one by one, as plain text (a small
model copes far better with one short sentence than with a JSON document of
many), then the report title and the value names. Values and flags are not
translated: they stay as computed.

Every translated sentence is checked again (app.validate.check_translation):
the words for normal / above / below in the target language must match the
flags of the values it cites, no new numbers and the measured values kept,
no advice or diagnosis words, the target script, not left in German. A
failing sentence gets one more attempt with its problems; if it still fails
it is left out, and the translation is rejected if a value outside its range
would go unexplained. The opening and closing sentences are fixed texts per
language (app.languages), not translated by the model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.explain import Explanation, ExplanationRejectedError, Removed
from app.languages import GERMAN, Language
from app.llm import Model
from app.validate import Sentence, check_translation

MAX_ATTEMPTS = 2
QUOTES = "\"'„“”«»‚‘’ "


def system_prompt(lang: Language) -> str:
    script = (
        f" Write only in {lang.name_en}, in its own script; never answer in German."
        if lang.script
        else f" Write only in {lang.name_en}; never answer in German."
    )
    return (
        f"You translate German sentences for patients into {lang.name_en}. "
        "Translate faithfully into simple everyday language. Do not add, remove or change "
        "information and do not explain more than the German sentence does. Keep every number, "
        "especially the patient's measured value, using the digits 0-9 only (a decimal comma may "
        "become a decimal point). Keep units. "
        'Translate "im Referenzbereich", "oberhalb des Referenzbereichs" and "unterhalb des '
        'Referenzbereichs" literally (within / above / below the reference range). '
        "Answer with the translation only, without quotes or comments." + script
    )


def user_prompt(text: str, lang: Language) -> str:
    """'German: ...' / 'English:': the plain pattern small models follow best."""
    return f"German: {text}\n{lang.name_en}:"


@dataclass(frozen=True)
class TranslatedSentence:
    text: str
    text_de: str
    sources: list[str]  # fact ids
    origin: str  # "model" or "system"


@dataclass
class Translation:
    language: Language
    title: str
    #: Fact id -> value name in the target language
    names: dict[str, str]
    sentences: list[TranslatedSentence]
    attempts: int = 0
    removed: list[Removed] = field(default_factory=list)


def german(explanation: Explanation, title: str) -> Translation:
    """German needs no translation: the checked sentences as they are."""
    return Translation(
        language=GERMAN,
        title=title,
        names={f.id: f.name for f in explanation.facts.facts},
        sentences=[
            TranslatedSentence(s.text, s.text, s.sources, s.origin) for s in explanation.sentences
        ],
    )


def clean(answer: str) -> str:
    """First line of the answer, without quotes the model may add."""
    line = next((part for part in answer.strip().splitlines() if part.strip()), "")
    return line.strip().strip(QUOTES).strip()


async def _translate_sentence(
    model: Model, original: Sentence, facts_by_id: dict, lang: Language
) -> tuple[str, list[str], int]:
    """(translation, remaining problems, attempts) for one checked German sentence."""
    prompt = user_prompt(original.text, lang)
    best_text, best_problems, attempts = "", ["Satz fehlt in der Übersetzung"], 0
    for _ in range(MAX_ATTEMPTS):
        attempts += 1
        text = clean(await model.generate(system_prompt(lang), prompt))
        problems = (
            check_translation(Sentence(text, original.sources), original, facts_by_id, lang)
            if text
            else ["Satz fehlt in der Übersetzung"]
        )
        if attempts == 1 or len(problems) < len(best_problems):
            best_text, best_problems = text, problems
        if not problems:
            break
        prompt = (
            f"Your last translation of this sentence was:\n{text}\n"
            f"It broke these rules (named in German): {'; '.join(problems)}\n"
            f"Translate again and keep all rules.\n\n{user_prompt(original.text, lang)}"
        )
    return best_text, best_problems, attempts


NAME_LINE = re.compile(r"^\s*(F[0-9]+)\s*[:.)-]\s*(.+)$")


async def _translate_names(
    model: Model, explanation: Explanation, lang: Language
) -> dict[str, str]:
    lines = "\n".join(f"{f.id}: {f.name}" for f in explanation.facts.facts)
    answer = await model.generate(
        system_prompt(lang)
        + " Translate the names of laboratory values below. Keep the ids and the format "
        '"F1: name", one per line.',
        lines,
    )
    names = {}
    for line in answer.splitlines():
        match = NAME_LINE.match(line)
        if match:
            names[match.group(1)] = match.group(2).strip().strip(QUOTES)
    return names


async def translate(
    model: Model, explanation: Explanation, title: str, lang: Language
) -> Translation:
    if lang.code == GERMAN.code:
        return german(explanation, title)
    facts_by_id = explanation.facts.by_id()
    kept: list[TranslatedSentence] = []
    removed: list[Removed] = []
    attempts = 0
    for s in explanation.sentences:
        if s.origin != "model":
            continue
        original = Sentence(s.text, s.sources)
        text, problems, used = await _translate_sentence(model, original, facts_by_id, lang)
        attempts += used
        if problems:
            removed.append(Removed(text or s.text, [f"Übersetzung: {p}" for p in problems]))
        else:
            kept.append(TranslatedSentence(text, s.text, s.sources, "model"))

    covered = {fid for t in kept for fid in t.sources}
    missing = [
        f"Übersetzung ({lang.name_de}): {f.id} ({f.name}) liegt außerhalb des Referenzbereichs, "
        "wird aber nicht erklärt"
        for f in explanation.facts.facts
        if f.flag in ("high", "low") and f.id not in covered
    ]
    if missing or not kept:
        details = [f"{r.text} → {'; '.join(r.problems)}" for r in removed]
        raise ExplanationRejectedError(
            (missing or [f"Übersetzung ({lang.name_de}): keine gültigen Sätze"]) + details
        )

    title_answer = clean(await model.generate(system_prompt(lang), user_prompt(title, lang)))
    usable_title = title_answer and (not lang.script or lang.script.search(title_answer))
    final_title = title_answer if usable_title else title
    names = await _translate_names(model, explanation, lang)
    opening = lang.opening(final_title, explanation.facts.effective)
    sentences = [
        TranslatedSentence(opening, explanation.sentences[0].text, [], "system"),
        *kept,
        TranslatedSentence(lang.closing, explanation.sentences[-1].text, [], "system"),
    ]
    return Translation(
        language=lang,
        title=final_title,
        names={f.id: names.get(f.id) or f.name for f in explanation.facts.facts},
        sentences=sentences,
        attempts=attempts,
        removed=removed,
    )
