"""Translations: checked German sentences, translated one by one and checked again."""

import asyncio
import json

import pytest

from app.explain import ExplanationRejectedError, explain
from app.languages import ARABIC, ENGLISH, LANGUAGES, TURKISH, UKRAINIAN
from app.llm import FakeModel
from app.translate import translate
from app.validate import Sentence, check_sentence, check_translation
from tests.conftest import sample_facts

FACTS = (
    sample_facts().by_id()
)  # F1 glucose normal, F2 potassium high, F3 creatinine normal, F4 eGFR none
GERMAN = {
    "sentences": [
        {
            "text": "Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs.",
            "sources": ["F2"],
        },
        {"text": "Blutzucker und Kreatinin liegen im Referenzbereich.", "sources": ["F1", "F3"]},
    ]
}
EN_POTASSIUM = "Your potassium is 5.6 mmol/L, above the reference range."
EN_NORMAL = "Blood sugar and creatinine are within the reference range."
EN_TITLE = "Electrolytes, kidney, blood sugar"
EN_NAMES = "F1: Blood sugar\nF2: Potassium\nF3: Creatinine\nF4: eGFR"


class Scripted(FakeModel):
    def __init__(self, *answers):
        super().__init__()
        self.answers = list(answers)

    async def generate(self, system, prompt, schema=None):
        self.calls.append((system, prompt, schema))
        answer = self.answers.pop(0)
        return answer if isinstance(answer, str) else json.dumps(answer)


def run(lang, *answers):
    model = Scripted(GERMAN, *answers)

    async def scenario():
        explanation = await explain(model, sample_facts(), "51990-0")
        return await translate(model, explanation, "Elektrolyte, Niere, Blutzucker", lang), model

    return asyncio.run(scenario())


def test_english_translation_with_fixed_opening_and_closing():
    result, model = run(ENGLISH, f'"{EN_POTASSIUM}"', EN_NORMAL, EN_TITLE, EN_NAMES)
    texts = [s.text for s in result.sentences]
    assert (
        texts[0]
        == "Here is a plain-language explanation of your laboratory report “Electrolytes, kidney, blood sugar” from 22.08.2026."
    )
    assert texts[1] == EN_POTASSIUM  # quotes the model added are removed
    assert texts[-1] == ENGLISH.closing
    assert (
        result.sentences[1].text_de
        == "Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs."
    )
    assert result.sentences[1].sources == ["F2"]
    assert result.names["F2"] == "Potassium"
    assert result.attempts == 2  # one call per sentence
    system, prompt, schema = model.calls[1]
    assert "into English" in system and schema is None  # plain text, sentence by sentence
    assert prompt.splitlines() == [
        "German: Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs.",
        "English:",
    ]


def test_german_needs_no_translation():
    result, model = run(LANGUAGES["de"])
    assert len(model.calls) == 1  # only the explanation, no translation call
    assert all(s.text == s.text_de for s in result.sentences)


def test_a_failing_sentence_is_retried_with_its_problems():
    result, model = run(
        ENGLISH, EN_POTASSIUM, "Blood sugar and creatinine are high.", EN_NORMAL, EN_TITLE, EN_NAMES
    )
    assert result.attempts == 3
    assert "It broke these rules" in model.calls[3][1]
    assert [s.text for s in result.sentences if s.origin == "model"] == [EN_POTASSIUM, EN_NORMAL]


def test_failing_normal_sentence_is_left_out():
    bad = "Blood sugar and creatinine are 99 and within the reference range."
    result, _ = run(ENGLISH, EN_POTASSIUM, bad, bad, EN_TITLE, EN_NAMES)
    assert [s.text for s in result.sentences if s.origin == "model"] == [EN_POTASSIUM]
    assert any("Zahl 99" in p for p in result.removed[0].problems)


def test_unexplained_abnormal_value_rejects_the_translation():
    bad = "Your potassium is 5.6 mmol/L, which is normal."
    with pytest.raises(ExplanationRejectedError) as err:
        run(ENGLISH, bad, bad, EN_NORMAL)
    assert any("F2 (Kalium)" in p for p in err.value.problems)
    assert any("nennt einen Wert normal" in p for p in err.value.problems)  # the reason is reported


def test_title_in_the_wrong_script_falls_back_to_german():
    arabic = "البوتاسيوم لديك 5.6 mmol/L وهو أعلى من النطاق المرجعي."
    normal = "سكر الدم والكرياتينين ضمن النطاق المرجعي."
    result, _ = run(ARABIC, arabic, normal, "Electrolytes", "F1: سكر الدم")
    assert result.title == "Elektrolyte, Niere, Blutzucker"
    assert result.names["F1"] == "سكر الدم" and result.names["F2"] == "Kalium"


# --- per-language checks ---------------------------------------------------------


def original(
    text="Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs.", sources=("F2",)
):
    return Sentence(text, list(sources))


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        (ENGLISH, EN_POTASSIUM),
        (TURKISH, "Potasyum değeriniz 5,6 mmol/L ile referans aralığının üzerinde."),
        (ARABIC, "البوتاسيوم لديك 5.6 mmol/L وهو أعلى من النطاق المرجعي."),
        (UKRAINIAN, "Ваш калій становить 5,6 ммоль/л, це вище референтного діапазону."),
    ],
)
def test_good_translations_pass(lang, text):
    assert check_translation(Sentence(text, ["F2"]), original(), FACTS, lang) == []


def test_a_range_limit_may_be_left_out_but_not_the_value():
    with_range = original(
        "Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs von 3,5 bis 5,1 mmol/L."
    )
    assert check_translation(Sentence(EN_POTASSIUM, ["F2"]), with_range, FACTS, ENGLISH) == []
    found = check_translation(
        Sentence("Your potassium is above the reference range.", ["F2"]), with_range, FACTS, ENGLISH
    )
    assert any("Messwert von Kalium fehlt" in p for p in found)


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        # the limit words describe the range, not the value
        (UKRAINIAN, "Ваш калій 5,6 ммоль/л, це перевищує нормальний діапазон (до 5,1 ммоль/л)."),
        (
            TURKISH,
            "Potasyum değeriniz 5,6 mmol/L ile referans aralığının üstünde (referans aralığı 5,1 mmol/L'nin altında).",
        ),
        (ENGLISH, "Your potassium is 5.6 mmol/L, above the reference range of under 5.1 mmol/L."),
        # "the normal range" names the range (sentences MedGemma wrote)
        (ENGLISH, "Your potassium is 5.6 mmol/L, above the normal range."),
        (ARABIC, "يبلغ مستوى البوتاسيوم لديك 5.6 ملمول/لتر فوق النطاق الطبيعي (أقل من 5.1)."),
        (
            UKRAINIAN,
            "Ваш калій становить 5,6 ммоль/л, що вище за нормальний рівень (до 5,1 ммоль/л).",
        ),
        (TURKISH, "Potasyum değeriniz 5,6 mmol/L ile normal değerin (altı 5,1 mmol/L) üzerinde."),
        (UKRAINIAN, "Ваш калій знаходиться вище норми, 5,6 ммоль/л, норма 3,5-5,1 ммоль/л."),
        # "при нормі" = "with a norm of" (found by the evaluation)
        (UKRAINIAN, "Ваш калій знаходиться вище норми, 5,6 ммоль/л, при нормі 3,5-5,1 ммоль/л."),
    ],
)
def test_range_phrases_are_not_read_as_judgements(lang, text):
    with_range = original(
        "Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs von 3,5 bis 5,1 mmol/L."
    )
    assert check_translation(Sentence(text, ["F2"]), with_range, FACTS, lang) == []


@pytest.mark.parametrize(
    ("lang", "text", "expected"),
    [
        (ENGLISH, "Your potassium is 5.6 mmol/L and normal.", "normal"),
        (ENGLISH, "Your potassium is 5.6 mmol/L, above the range; avoid bananas.", "Empfehlung"),
        (
            ENGLISH,
            "Your potassium is 5.6 mmol/L, above the range, which suggests kidney disease.",
            "Diagnose",
        ),
        (ENGLISH, "Your potassium is above the reference range.", "Messwert von Kalium fehlt"),
        (ENGLISH, "Your potassium is 5.6 mmol/L, above the range of 7 mmol/L.", "neue Zahl"),
        (TURKISH, "Potasyum değeriniz 5,6 mmol/L ile normal.", "normal"),
        (ARABIC, "البوتاسيوم لديك ٥٫٦ mmol/L وهو أعلى من النطاق المرجعي.", "Ziffern"),
        (ARABIC, "Your potassium is 5.6 mmol/L, above the reference range.", "Schrift"),
        (UKRAINIAN, "Ваш калій 5,6 ммоль/л у межах норми.", "normal"),
        # contradicts itself: "above the norm ... within 3.5 to 5.1" (seen in the evaluation)
        (
            UKRAINIAN,
            "Ваш калій знаходиться вище норми, 5,6 ммоль/л, у межах від 3,5 до 5,1 ммоль/л.",
            "normal",
        ),
        (
            ENGLISH,
            "Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs.",
            "nicht übersetzt",
        ),
    ],
)
def test_bad_translations_are_caught(lang, text, expected):
    found = check_translation(Sentence(text, ["F2"]), original(), FACTS, lang)
    assert any(expected in p for p in found), found


def test_arabic_abnormal_is_not_read_as_normal():
    # "غير طبيعي" (abnormal) contains "طبيعي" (normal)
    found = check_sentence(Sentence("البوتاسيوم 5.6 غير طبيعي.", ["F2"]), FACTS, ARABIC)
    assert not any("normal" in p for p in found)


def test_fixed_texts_exist_for_every_language():
    for lang in LANGUAGES.values():
        assert "{title}" in lang.opening_template
        assert lang.closing
    assert ARABIC.rtl and not ENGLISH.rtl
