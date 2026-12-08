"""Facts: values, reference ranges and flags are computed by code."""

import pytest

from app.facts import flag_for, german_number, reference_range, reference_table, report_facts
from tests.conftest import fact, observation, report, results, sample_facts


def test_flags_ranges_and_german_formatting():
    facts = sample_facts()
    glucose, potassium, creatinine, egfr = (fact(facts, f"F{i}") for i in range(1, 5))
    assert (glucose.name, glucose.shown_value, glucose.range_text, glucose.flag) == (
        "Blutzucker (Glukose)", "73,14 mg/dL", "70–100 mg/dL", "normal",
    )  # fmt: skip
    assert glucose.note == "gilt nüchtern"
    assert potassium.flag == "high"
    assert potassium.source == "Observation/o2"
    assert creatinine.range_text == "0,6–1,1 mg/dL"  # female range
    assert egfr.flag == "none" and egfr.range_text is None
    assert egfr.shown_value == "85,2 ml/min"


def test_sex_specific_range_depends_on_patient():
    male = report_facts(report(), results(), "male")
    assert fact(male, "F3").range_text == "0,7–1,3 mg/dL"
    unknown = report_facts(report(), results(), None)
    assert fact(unknown, "F3").flag == "none"  # no sex, no sex-specific range


def test_unit_mismatch_gives_no_range():
    # The table's glucose range is in mg/dL; a value in mmol/L must not be judged by it.
    entry, low, high = reference_range("2339-0", "mmol/L", None)
    assert entry is not None and low is None and high is None


def test_one_sided_targets():
    facts = report_facts(
        report(results=("l1", "l2")),
        [observation("l1", "2093-3", 240, "mg/dL"), observation("l2", "2085-9", 45, "mg/dL")],
        "female",
    )
    total, hdl = fact(facts, "F1"), fact(facts, "F2")
    assert (total.range_text, total.flag) == ("unter 200 mg/dL", "high")
    assert (hdl.range_text, hdl.flag) == ("über 50 mg/dL", "low")


@pytest.mark.parametrize(
    ("value", "flag"),
    [(3.4, "low"), (3.5, "normal"), (5.1, "normal"), (5.2, "high"), (None, "none")],
)
def test_flag_boundaries_are_inclusive(value, flag):
    assert flag_for(value, 3.5, 5.1) == flag


def test_german_number():
    assert german_number(73.14) == "73,14"
    assert german_number(5.0) == "5"
    assert german_number(0.876) == "0,88"


def test_reference_table_names_its_source():
    source = reference_table()["source"]
    assert "oldid=" in source["url"]  # a fixed revision, not a moving page
    assert "not for clinical use" in source["note"]
