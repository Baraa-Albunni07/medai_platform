"""The FHIR transaction that stores an analysis (pure, no server)."""

import base64
import dataclasses
import json
from datetime import UTC, datetime

import pytest

from app.analysis import analyse_ecg
from app.model import FakeModel
from app.rhythm import Rhythm
from app.signal import read_ecg
from app.writeback import SNOMED_CODES, build_transaction, conclusion
from tests.conftest import ecg_observation

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
DOCTOR = {"reference": "Practitioner/d1", "display": "Dr. Demo"}


@pytest.fixture
def ecg() -> dict:
    return {**ecg_observation(), "effectiveDateTime": "2020-05-01T09:30:00+00:00"}


@pytest.fixture
def analysis(ecg):
    return analyse_ecg(FakeModel(), read_ecg(ecg))


def transaction(ecg, analysis) -> list[dict]:
    bundle = build_transaction(analysis, FakeModel().info, ecg, 10.0, 500, DOCTOR, NOW)
    assert bundle["type"] == "transaction"
    return bundle["entry"]


def test_entries_in_documented_order(ecg, analysis):
    entries = transaction(ecg, analysis)
    types = [e["resource"]["resourceType"] for e in entries]
    assert types == ["Device"] + ["Observation"] * 7 + ["DiagnosticReport", "Provenance"]
    assert entries[0]["request"] == {"method": "PUT", "url": "Device/medai-k1-fake"}
    assert all(e["request"]["method"] == "POST" for e in entries[1:])


def test_findings_are_preliminary_coded_and_derived_from_the_ecg(ecg, analysis):
    findings = [e["resource"] for e in transaction(ecg, analysis)[1:7]]
    for obs, finding in zip(findings, analysis.findings, strict=True):
        assert obs["status"] == "preliminary"
        assert obs["subject"] == {"reference": "Patient/p1"}
        assert obs["derivedFrom"] == [{"reference": "Observation/e1"}]
        assert obs["effectiveDateTime"] == "2020-05-01T09:30:00+00:00"
        codes = {c["system"]: c["code"] for c in obs["code"]["coding"]}
        assert codes["http://snomed.info/sct"] == SNOMED_CODES[finding.code]
        assert codes["urn:medai:k1:finding"] == finding.code
        assert obs["valueQuantity"]["value"] == finding.probability
        assert obs["component"][0]["valueQuantity"]["value"] == finding.threshold
        expected = "POS" if finding.positive else "NEG"
        assert obs["interpretation"][0]["coding"][0]["code"] == expected
        assert obs["device"]["reference"] == "Device/medai-k1-fake"


def test_heart_rate_is_measured_by_code(ecg, analysis):
    rate = transaction(ecg, analysis)[7]["resource"]
    assert rate["code"]["coding"][0]["code"] == "8867-4"
    assert rate["valueQuantity"]["value"] == pytest.approx(75, abs=1)
    assert rate["valueQuantity"]["code"] == "/min"
    assert "kein KI-Modell" in rate["method"]["text"]
    assert "device" not in rate


def test_unmeasurable_rate_is_marked_absent(ecg, analysis):
    flat = dataclasses.replace(analysis, rhythm=Rhythm([], [], None, None))
    rate = transaction(ecg, flat)[7]["resource"]
    assert "valueQuantity" not in rate
    assert rate["dataAbsentReason"]["text"] == "nicht messbar"


def test_report_points_at_its_observations_not_at_the_ecg(ecg, analysis):
    entries = transaction(ecg, analysis)
    report = entries[8]["resource"]
    assert report["status"] == "preliminary"
    categories = [c["coding"][0]["code"] for c in report["category"]]
    assert categories == ["EC", "ai-ecg-analysis"]
    refs = [r["reference"] for r in report["result"]]
    assert refs == [e["fullUrl"] for e in entries[1:8]]
    assert "Observation/e1" not in refs

    data = json.loads(base64.b64decode(report["presentedForm"][0]["data"]))
    assert data["ecg"] == "Observation/e1"
    assert data["requested_by"] == DOCTOR
    assert [f["code"] for f in data["findings"]] == list(SNOMED_CODES)
    assert len(data["evidence"]) == 6 and data["rhythm"]["beats"] == 12


def test_provenance_names_model_doctor_and_sources(ecg, analysis):
    entries = transaction(ecg, analysis)
    provenance = entries[9]["resource"]
    assert [t["reference"] for t in provenance["target"]] == [
        entries[8]["fullUrl"],
        *(e["fullUrl"] for e in entries[1:8]),
    ]
    roles = {a["type"]["coding"][0]["code"]: a["who"] for a in provenance["agent"]}
    assert roles["author"]["reference"] == "Device/medai-k1-fake"
    assert roles["enterer"] == DOCTOR
    assert provenance["entity"][0]["what"] == {"reference": "Observation/e1"}


def test_conclusion_names_positive_findings_rate_and_hints(analysis):
    assert "Keiner der sechs Befunde" in conclusion(analysis)
    af = dataclasses.replace(analysis.findings[4], probability=0.8123, positive=True)
    changed = dataclasses.replace(
        analysis,
        findings=[*analysis.findings[:4], af, analysis.findings[5]],
        hints=["Modell meldet Vorhofflimmern, die RR-Abstände sind aber regelmäßig."],
    )
    text = conclusion(changed)
    assert text.startswith("KI-Analyse (vorläufig, ärztlich zu prüfen).")
    assert "Über der Schwelle: Vorhofflimmern (81 %, Schwelle 50,0 %)." in text
    assert "Gemessene Herzfrequenz 75/min" in text
    assert "Hinweis: Modell meldet Vorhofflimmern" in text
