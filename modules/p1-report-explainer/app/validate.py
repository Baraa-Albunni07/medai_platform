"""Deterministic checks of every sentence the model writes.

A sentence passes only if
- it cites at least one fact, and only facts of this report;
- every number in it is a value or a range limit of a fact it cites;
- what it says about normal / outside the range matches the computed flags
  of the facts it cites (the model must not judge values itself);
- it contains no diagnosis, speculation about diseases or causes, and no
  advice on medication, treatment or diet.

The word lists are deliberately strict: a wrongly rejected sentence costs a
retry, a wrongly accepted one could mislead a patient.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.facts import Fact

MAX_SENTENCE_CHARS = 320

NUMBER = re.compile(r"(?<![A-Za-z0-9])[0-9]+(?:[.,][0-9]+)?")

SAYS_NORMAL = re.compile(
    r"\b(im (referenz|norm)bereich|innerhalb des (referenz|norm)bereichs|normal(e|en|er|es)?|"
    r"unauffällig|in ordnung)\b",
    re.IGNORECASE,
)
SAYS_HIGH = re.compile(
    r"(oberhalb|erhöht|zu hoch|über dem (referenz|norm)|höher als (der|die|das) (referenz|norm))",
    re.IGNORECASE,
)
SAYS_LOW = re.compile(
    r"(unterhalb|erniedrigt|zu niedrig|unter dem (referenz|norm)|"
    r"niedriger als (der|die|das) (referenz|norm))",
    re.IGNORECASE,
)
SAYS_OUTSIDE = re.compile(r"(außerhalb|auffällig(?<!unauffällig)|abweich)", re.IGNORECASE)

ADVICE = re.compile(
    r"(medikament|tablette|arznei|einnehm|dosis|dosier|therapie|behandl|diät|ernährung|"
    r"empfehl|\b(sollten|müssen) sie\b|\bsie (sollten|müssen)\b|"
    r"\b(essen|trinken|vermeiden|verzichten)\b)",
    re.IGNORECASE,
)
DIAGNOSIS = re.compile(
    r"(diagnos|krankheit|erkrank|störung|insuffizienz|versagen|diabetes|zuckerkrankheit|"
    r"anämie|blutarmut|entzündung|infektion|krebs|tumor|\bhyper\w+|\bhypo\w+|"
    r"deutet (auf|darauf)|deuten (auf|darauf)|hinweis auf|spricht für|sprechen für|"
    r"ursache|liegt (das|es) (an|daran)|leiden)",
    re.IGNORECASE,
)


# Small models sometimes repeat the source ids in the text ("... [F1]").
ID_TAGS = re.compile(r"\s*[\[(]\s*F[0-9]+(\s*,\s*F[0-9]+)*\s*[\])]")


@dataclass(frozen=True)
class Sentence:
    text: str
    sources: list[str]


def parse_number(token: str) -> float:
    return float(token.replace(",", "."))


def allowed_numbers(facts: list[Fact]) -> set[float]:
    """Values and range limits of the cited facts, also rounded as people write them."""
    allowed: set[float] = set()
    for fact in facts:
        for number in (fact.value, fact.low, fact.high):
            if number is not None:
                allowed.update(round(number, digits) for digits in (0, 1, 2))
    return allowed


def check_sentence(sentence: Sentence, facts_by_id: dict[str, Fact]) -> list[str]:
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
    if SAYS_HIGH.search(text) and "high" not in flags:
        problems.append("nennt einen Wert erhöht, der laut Befund nicht oberhalb liegt")
    if SAYS_LOW.search(text) and "low" not in flags:
        problems.append("nennt einen Wert erniedrigt, der laut Befund nicht unterhalb liegt")
    if SAYS_OUTSIDE.search(text) and not flags & {"high", "low"}:
        problems.append(
            "nennt einen Wert auffällig, der laut Befund nicht außerhalb des Referenzbereichs liegt"
        )
    if SAYS_NORMAL.search(text) and "normal" not in flags:
        problems.append("nennt einen Wert normal, der laut Befund nicht im Referenzbereich liegt")

    if ADVICE.search(text):
        problems.append("enthält eine Empfehlung zu Medikamenten, Behandlung oder Ernährung")
    if DIAGNOSIS.search(text):
        problems.append("enthält eine Diagnose oder Vermutung über Krankheiten oder Ursachen")
    return problems


def parse_answer(raw: str) -> list[Sentence]:
    """The model's JSON answer as sentences; ValueError if it is not usable."""
    import json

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
