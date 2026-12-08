"""Deterministic checks of every sentence the model writes.

A sentence passes only if
- it cites at least one fact, and only facts of this report;
- every number in it is a value or a range limit of a fact it cites;
- what it says about normal / outside the range matches the computed flags
  of the facts it cites (the model must not judge values itself);
- it contains no diagnosis, speculation about diseases or causes, and no
  advice on medication, treatment or diet.

Translations are checked with the word lists of their language
(app.languages) and must, in addition, keep every number of the German
sentence, use Western digits and be written in the language's script.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass

from app.facts import Fact
from app.languages import GERMAN, Language

MAX_SENTENCE_CHARS = 320

NUMBER = re.compile(r"(?<![A-Za-z0-9])[0-9]+(?:[.,][0-9]+)?")
EASTERN_DIGITS = re.compile(r"[٠-٩۰-۹]")
# Words that only a sentence still in German contains
STILL_GERMAN = re.compile(r"\b(referenzbereich\w*|liegt|liegen|ihr|ihre|der wert)\b", re.IGNORECASE)

# Small models sometimes repeat the source ids in the text ("... [F1]").
ID_TAGS = re.compile(r"\s*[\[(]\s*F[0-9]+(\s*,\s*F[0-9]+)*\s*[\])]")


@dataclass(frozen=True)
class Sentence:
    text: str
    sources: list[str]


def parse_number(token: str) -> float:
    return float(token.replace(",", "."))


def numbers_in(text: str) -> list[float]:
    return [round(parse_number(token), 2) for token in NUMBER.findall(text)]


def allowed_numbers(facts: list[Fact]) -> set[float]:
    """Values and range limits of the cited facts, also rounded as people write them."""
    allowed: set[float] = set()
    for fact in facts:
        for number in (fact.value, fact.low, fact.high):
            if number is not None:
                allowed.update(round(number, digits) for digits in (0, 1, 2))
    return allowed


def check_sentence(
    sentence: Sentence, facts_by_id: dict[str, Fact], lang: Language = GERMAN
) -> list[str]:
    """Problems of one sentence; empty if it passes."""
    problems: list[str] = []
    text = sentence.text.strip()
    if not text:
        return ["leerer Satz"]
    if len(text) > MAX_SENTENCE_CHARS:
        problems.append("Satz zu lang")
    unknown = [s for s in sentence.sources if s not in facts_by_id]
    if unknown:
        problems.append(f"unbekannte Quellen {unknown}")
    cited = [facts_by_id[s] for s in sentence.sources if s in facts_by_id]
    if not cited:
        problems.append("Satz nennt keine Quelle")
        return problems

    allowed = allowed_numbers(cited)
    for token in NUMBER.findall(text):
        if round(parse_number(token), 2) not in allowed:
            problems.append(f"Zahl {token} steht nicht in den zitierten Werten")

    flags = {fact.flag for fact in cited}
    # "unter 200" / "вище 50" describe the range, not the value: not a judgement
    judged = lang.range_phrase.sub(" ", text) if lang.range_phrase else text
    normal_text = lang.not_normal.sub(" ", judged) if lang.not_normal else judged
    if lang.says_high.search(judged) and "high" not in flags:
        problems.append("nennt einen Wert erhöht, der laut Befund nicht oberhalb liegt")
    if lang.says_low.search(judged) and "low" not in flags:
        problems.append("nennt einen Wert erniedrigt, der laut Befund nicht unterhalb liegt")
    if lang.says_outside.search(judged) and not flags & {"high", "low"}:
        problems.append(
            "nennt einen Wert auffällig, der laut Befund nicht außerhalb des Referenzbereichs liegt"
        )
    if lang.says_normal.search(normal_text) and "normal" not in flags:
        problems.append("nennt einen Wert normal, der laut Befund nicht im Referenzbereich liegt")

    if lang.advice.search(text):
        problems.append("enthält eine Empfehlung zu Medikamenten, Behandlung oder Ernährung")
    if lang.diagnosis.search(text):
        problems.append("enthält eine Diagnose oder Vermutung über Krankheiten oder Ursachen")
    return problems


def check_translation(
    translated: Sentence, original: Sentence, facts_by_id: dict[str, Fact], lang: Language
) -> list[str]:
    """Problems of a translated sentence: the general checks in the target
    language, plus: no number that the German original does not have, the
    measured values of the original kept (a range limit may be left out:
    less information, not wrong information), Western digits, the right
    script, and not simply left in German."""
    problems = check_sentence(translated, facts_by_id, lang)
    text = translated.text
    if EASTERN_DIGITS.search(text):
        problems.append("verwendet andere Ziffern als 0-9")
    translated_numbers, original_numbers = (
        Counter(numbers_in(text)),
        Counter(numbers_in(original.text)),
    )
    if translated_numbers - original_numbers:
        problems.append("Zahlen weichen vom deutschen Original ab (neue Zahl)")
    for source in original.sources:
        fact = facts_by_id.get(source)
        if fact is None or fact.value is None:
            continue
        variants = {round(fact.value, digits) for digits in (0, 1, 2)}
        if variants & set(original_numbers) and not variants & set(translated_numbers):
            problems.append(f"Messwert von {fact.name} fehlt in der Übersetzung")
    if lang.script and not lang.script.search(text):
        problems.append(f"nicht in der Schrift der Zielsprache ({lang.name_de}) geschrieben")
    if text.strip() == original.text.strip() or STILL_GERMAN.search(text):
        problems.append("nicht übersetzt (noch Deutsch)")
    return problems


def parse_answer(raw: str) -> list[Sentence]:
    """The model's JSON answer as sentences; ValueError if it is not usable."""
    data = json.loads(raw)
    items = data.get("sentences") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError("Antwort ohne Liste 'sentences'")
    sentences = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise ValueError("Satz ohne Text")
        sources = item.get("sources") or []
        if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
            raise ValueError("Quellen sind keine Liste von IDs")
        text = ID_TAGS.sub("", item["text"]).strip()
        sentences.append(Sentence(text=text, sources=[s.strip() for s in sources]))
    return sentences
