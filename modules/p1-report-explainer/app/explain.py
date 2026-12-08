"""From a report to a checked explanation.

1. The facts (values, ranges, flags) are computed by code (app.facts).
2. The model phrases them as JSON sentences citing fact ids (app.prompt).
3. Every sentence is checked (app.validate). If anything fails, the model
   gets one more attempt with the list of problems.
4. Sentences that still fail are removed (and reported). The explanation is
   rejected altogether if a value outside its range would go unexplained or
   nothing is left.
5. Code adds the opening sentence and the closing "talk to your doctor"
   sentence, so they are always there and always the same.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from app.facts import Fact, ReportFacts, reference_table
from app.llm import Model, ModelInfo
from app.prompt import SCHEMA, SYSTEM, retry_prompt, user_prompt
from app.validate import Sentence, check_sentence, parse_answer

CLOSING = (
    "Bitte besprechen Sie diesen Befund mit Ihrer Ärztin oder Ihrem Arzt. "
    "Nur sie können die Werte im Zusammenhang mit Ihrer Gesundheit beurteilen."
)
MAX_ATTEMPTS = 2


class ExplanationRejectedError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class ExplainedSentence:
    text: str
    sources: list[str]  # fact ids
    origin: str  # "model" or "system"


@dataclass(frozen=True)
class Removed:
    text: str
    problems: list[str]


@dataclass
class Explanation:
    facts: ReportFacts
    model: ModelInfo
    sentences: list[ExplainedSentence]
    attempts: int
    removed: list[Removed] = field(default_factory=list)


@dataclass
class _Attempt:
    sentences: list[Sentence]
    problems: dict[int, list[str]]  # sentence index -> problems
    general: list[str]  # problems not tied to one sentence

    @property
    def problem_count(self) -> int:
        return sum(len(p) for p in self.problems.values()) + len(self.general)

    def all_problems(self) -> list[str]:
        listed = [f"Satz {i + 1}: {p}" for i, ps in self.problems.items() for p in ps]
        return listed + self.general


def panel_title(facts: ReportFacts, loinc: str | None) -> str:
    return reference_table().get("panels", {}).get(loinc or "", facts.title)


def opening(facts: ReportFacts, title: str) -> str:
    when = f" vom {facts.effective:%d.%m.%Y}" if facts.effective else ""
    return f"Hier ist eine Erklärung Ihres Laborbefunds „{title}“{when} in einfacher Sprache."


def evaluate(raw: str, facts_by_id: dict[str, Fact]) -> _Attempt:
    try:
        sentences = parse_answer(raw)
    except (ValueError, json.JSONDecodeError) as err:
        return _Attempt([], {}, [f"Antwort ist kein gültiges JSON: {err}"])
    problems = {i: p for i, s in enumerate(sentences) if (p := check_sentence(s, facts_by_id))}
    general = [] if sentences else ["keine Sätze"]
    general += uncovered_problems(sentences, problems, facts_by_id)
    return _Attempt(sentences, problems, general)


def uncovered_problems(
    sentences: list[Sentence], problems: dict[int, list[str]], facts_by_id: dict[str, Fact]
) -> list[str]:
    """Every value outside its range must be explained by a valid sentence."""
    covered = {source for i, s in enumerate(sentences) if i not in problems for source in s.sources}
    return [
        f"{fact.id} ({fact.name}) liegt außerhalb des Referenzbereichs, wird aber nicht erklärt"
        for fact in facts_by_id.values()
        if fact.flag in ("high", "low") and fact.id not in covered
    ]


async def explain(model: Model, facts: ReportFacts, panel_loinc: str | None) -> Explanation:
    info = await model.info()
    facts_by_id = facts.by_id()
    attempts: list[_Attempt] = []
    prompt = user_prompt(facts)
    for _ in range(MAX_ATTEMPTS):
        attempt = evaluate(await model.generate(SYSTEM, prompt, SCHEMA), facts_by_id)
        attempts.append(attempt)
        if attempt.problem_count == 0:
            break
        prompt = retry_prompt(facts, attempt.all_problems())

    best = min(attempts, key=lambda a: a.problem_count)
    kept = [s for i, s in enumerate(best.sentences) if i not in best.problems]
    removed = [Removed(best.sentences[i].text, p) for i, p in best.problems.items()]
    remaining = [p for p in best.general]  # coverage and format problems cannot be repaired
    if remaining or not kept:
        raise ExplanationRejectedError(remaining or ["keine gültigen Sätze"])

    title = panel_title(facts, panel_loinc)
    sentences = [
        ExplainedSentence(opening(facts, title), [], "system"),
        *(ExplainedSentence(s.text, s.sources, "model") for s in kept),
        ExplainedSentence(CLOSING, [], "system"),
    ]
    return Explanation(facts, info, sentences, attempts=len(attempts), removed=removed)
