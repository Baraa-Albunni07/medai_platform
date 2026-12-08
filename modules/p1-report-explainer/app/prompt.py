"""What the model is asked, and the shape its answer must have.

The model receives only the facts of one report, each with its value, the
reference range and the flag already computed. It answers as JSON (the
schema below, enforced by Ollama's structured output): a list of sentences,
each citing the fact ids it is about.
"""

from __future__ import annotations

from app.facts import FLAG_TEXT, ReportFacts

SYSTEM = """Du erklärst einen Laborbefund für eine Patientin oder einen Patienten in einfacher deutscher Sprache.

Regeln:
- Verwende NUR die Werte aus der Liste. Erfinde keine Werte, Zahlen oder Einheiten.
- Übernimm die Bewertung genau so, wie sie in der Liste steht ("im Referenzbereich", "oberhalb des Referenzbereichs", "unterhalb des Referenzbereichs"). Bewerte nichts selbst. Steht dort "keine Bewertung möglich", sage nicht, ob der Wert gut oder schlecht ist.
- Erkläre kurz und allgemein, wofür ein Wert steht (zum Beispiel: Kalium ist ein Mineralstoff, den Muskeln und Herz brauchen).
- Keine Diagnosen, keine Vermutungen über Krankheiten oder Ursachen, keine Empfehlungen zu Medikamenten, Behandlung, Ernährung oder Lebensstil.
- Kurze Sätze, keine Fachbegriffe ohne Erklärung, sprich die Person mit "Sie" an.
- Jeder Satz nennt in "sources" die IDs der Werte, um die es geht (zum Beispiel ["F2"]). Werte im Referenzbereich darfst du in einem Satz zusammenfassen und dann alle ihre IDs nennen.
- Werte außerhalb des Referenzbereichs bekommen jeweils einen eigenen Satz.
- Schreibe keinen Schlusssatz mit Hinweis auf Ärztin oder Arzt; der wird automatisch ergänzt.
- Schreibe die IDs nur in "sources", nicht in den Text.

Beispiel (andere Werte als in deinem Befund):
Werte:
F1: Kalium | Wert 5,6 mmol/L | Referenzbereich 3,5–5,1 mmol/L | Bewertung: oberhalb des Referenzbereichs
F2: Natrium | Wert 140 mmol/L | Referenzbereich 135–145 mmol/L | Bewertung: im Referenzbereich
F3: Chlorid | Wert 101 mmol/L | Referenzbereich 98–106 mmol/L | Bewertung: im Referenzbereich
Antwort:
{"sentences": [
  {"text": "Kalium ist ein Mineralstoff, den Muskeln, Nerven und das Herz brauchen.", "sources": ["F1"]},
  {"text": "Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs von 3,5 bis 5,1 mmol/L.", "sources": ["F1"]},
  {"text": "Natrium und Chlorid sind Salze im Blut, die den Wasserhaushalt mitsteuern.", "sources": ["F2", "F3"]},
  {"text": "Beide Werte liegen im Referenzbereich.", "sources": ["F2", "F3"]}
]}"""

SCHEMA: dict = {
    "type": "object",
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text", "sources"],
            },
        }
    },
    "required": ["sentences"],
}


def user_prompt(facts: ReportFacts) -> str:
    lines = [f"Befund: {facts.title}", "", "Werte:"]
    for fact in facts.facts:
        parts = [f"{fact.id}: {fact.name}", f"Wert {fact.shown_value}"]
        if fact.range_text:
            parts.append(f"Referenzbereich {fact.range_text}")
        parts.append(f"Bewertung: {FLAG_TEXT[fact.flag]}")
        if fact.note:
            parts.append(f"Hinweis: {fact.note}")
        lines.append(" | ".join(parts))
    lines += ["", 'Schreibe die Erklärung als JSON mit dem Feld "sentences".']
    return "\n".join(lines)


def retry_prompt(facts: ReportFacts, problems: list[str]) -> str:
    """Second attempt: the same task plus what was wrong with the first answer."""
    feedback = "\n".join(f"- {p}" for p in problems)
    return (
        f"{user_prompt(facts)}\n\nDeine letzte Antwort verletzte diese Regeln:\n{feedback}\n"
        "Schreibe die Erklärung neu und halte alle Regeln ein."
    )
