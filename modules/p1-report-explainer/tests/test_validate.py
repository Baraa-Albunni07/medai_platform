"""Every rule of the sentence check, with sentences a model might write."""

import pytest

from app.validate import Sentence, check_sentence, parse_answer
from tests.conftest import sample_facts

FACTS = (
    sample_facts().by_id()
)  # F1 glucose normal, F2 potassium high, F3 creatinine normal, F4 eGFR none


def problems(text: str, *sources: str) -> list[str]:
    return check_sentence(Sentence(text, list(sources)), FACTS)


def test_good_sentences_pass():
    assert problems("Ihr Blutzucker liegt mit 73,14 mg/dL im Referenzbereich.", "F1") == []
    assert problems("Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs.", "F2") == []
    assert problems("Der Referenzbereich für Kalium reicht von 3,5 bis 5,1 mmol/L.", "F2") == []
    assert problems("Blutzucker und Kreatinin liegen im Referenzbereich.", "F1", "F3") == []
    assert problems("Kalium ist ein Mineralstoff, den Muskeln und Herz brauchen.", "F2") == []
    assert problems("Für die eGFR gibt es hier keinen Referenzbereich.", "F4") == []


def test_rounded_values_are_fine():
    assert problems("Ihr Blutzucker liegt bei 73 mg/dL.", "F1") == []
    assert problems("Ihr Blutzucker liegt bei 73,1 mg/dL.", "F1") == []


@pytest.mark.parametrize(
    ("text", "sources", "expected"),
    [
        ("Ihr Blutzucker liegt bei 95 mg/dL.", ("F1",), "Zahl 95"),
        ("Ihr Kalium liegt bei 73,14.", ("F2",), "Zahl 73,14"),  # number of another fact
        ("Ihr Blutzucker ist leicht erhöht.", ("F1",), "erhöht"),
        ("Ihr Kalium ist normal.", ("F2",), "normal"),
        ("Ihr Kalium ist zu niedrig.", ("F2",), "erniedrigt"),
        ("Ihre eGFR ist unauffällig.", ("F4",), "normal"),
        ("Ihr Blutzucker ist auffällig.", ("F1",), "auffällig"),
        ("Das erhöhte Kalium deutet auf eine Nierenerkrankung hin.", ("F2",), "Diagnose"),
        ("Sie haben vermutlich Diabetes.", ("F1",), "Diagnose"),
        ("Die Ursache könnte Stress sein.", ("F2",), "Diagnose"),
        ("Sie sollten weniger Bananen essen.", ("F2",), "Empfehlung"),
        ("Ein Medikament kann das Kalium senken.", ("F2",), "Empfehlung"),
        ("Vermeiden Sie kaliumreiche Lebensmittel.", ("F2",), "Empfehlung"),
        ("Ihr Kalium ist erhöht.", ("F9",), "unbekannte Quellen"),
        ("Ihr Kalium ist erhöht.", (), "keine Quelle"),
    ],
)
def test_rule_violations_are_caught(text, sources, expected):
    found = problems(text, *sources)
    assert any(expected in p for p in found), found


def test_mixed_sentence_needs_the_matching_fact():
    # "erhöht" is fine if the sentence also cites the high value
    assert problems("Kalium ist erhöht, Blutzucker liegt im Referenzbereich.", "F1", "F2") == []


def test_unauffaellig_is_not_read_as_auffaellig():
    assert problems("Ihr Blutzucker ist unauffällig.", "F1") == []


def test_id_tags_are_removed_from_the_text():
    [sentence] = parse_answer(
        '{"sentences": [{"text": "Der Wert liegt im Referenzbereich. [F1, F3]", "sources": ["F1"]}]}'
    )
    assert sentence.text == "Der Wert liegt im Referenzbereich."


def test_parse_answer():
    sentences = parse_answer('{"sentences": [{"text": " Satz. ", "sources": [" F1 "]}]}')
    assert sentences == [Sentence("Satz.", ["F1"])]
    for bad in (
        '{"text": "x"}',
        '{"sentences": [{"sources": []}]}',
        '{"sentences": [{"text": "x", "sources": "F1"}]}',
    ):
        with pytest.raises(ValueError):
            parse_answer(bad)
