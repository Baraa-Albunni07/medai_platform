"""External-validation helpers: metrics and the PTB-XL record reader."""

import numpy as np
import pytest

from eval.metrics import auroc, counts, evaluate, rates
from eval.ptbxl import Record, read_wfdb

LEADS = ["I", "II", "III", "AVR", "AVL", "AVF", "V1", "V2", "V3", "V4", "V5", "V6"]


def test_auroc_extremes_and_ties():
    truth = np.array([0, 0, 1, 1], bool)
    assert auroc(truth, np.array([0.1, 0.2, 0.8, 0.9])) == 1.0
    assert auroc(truth, np.array([0.9, 0.8, 0.2, 0.1])) == 0.0
    assert auroc(truth, np.array([0.5, 0.5, 0.5, 0.5])) == 0.5
    # one of four positive-negative pairs is ordered wrongly
    assert auroc(truth, np.array([0.1, 0.6, 0.5, 0.9])) == 0.75
    assert np.isnan(auroc(np.array([1, 1], bool), np.array([0.2, 0.3])))


def test_counts_and_rates():
    truth = np.array([1, 1, 1, 0, 0, 0, 0, 0], bool)
    predicted = np.array([1, 1, 0, 1, 0, 0, 0, 0], bool)
    c = counts(truth, predicted)
    assert c == {"tp": 2, "fp": 1, "fn": 1, "tn": 4}
    r = rates(c)
    assert r["sensitivity"] == pytest.approx(2 / 3)
    assert r["specificity"] == pytest.approx(4 / 5)
    assert r["ppv"] == pytest.approx(2 / 3)
    assert r["f1"] == pytest.approx(2 / 3)


def test_evaluate_interval_contains_value():
    rng = np.random.default_rng(1)
    truth = rng.random(400) < 0.2
    score = np.clip(truth * 0.4 + rng.random(400) * 0.6, 0, 1)
    result = evaluate(truth, score, 0.5)
    assert result["positives"] == int(truth.sum())
    for key in ("sensitivity", "specificity", "ppv", "f1", "auroc"):
        low, high = result[key]["ci95"]
        assert low <= result[key]["value"] <= high


def wfdb(samples: np.ndarray, gain: str = "1000.0(0)/mV") -> tuple[str, bytes]:
    """A WFDB header and format-16 signal for (n, 12) int16 samples."""
    lines = [f"00001_hr 12 500 {len(samples)}"]
    for i, name in enumerate(LEADS):
        column = samples[:, i].astype(np.int64)
        lines.append(f"00001_hr.dat 16 {gain} 16 0 {column[0]} {column.sum() % 65536} 0 {name}")
    return "\n".join(lines) + "\n", samples.astype("<i2").tobytes()


def test_read_wfdb_in_millivolts():
    samples = np.tile(np.arange(12, dtype=np.int16) * 100, (50, 1))
    samples[:, 0] = np.arange(50) * 20
    ecg = read_wfdb(*wfdb(samples))
    assert ecg.rate == 500
    assert set(ecg.leads) == {"I", "II", "III", "aVR", "aVL", "aVF"} | {
        f"V{i}" for i in range(1, 7)
    }
    assert ecg.leads["aVR"][0] == pytest.approx(0.3)
    assert ecg.leads["I"][-1] == pytest.approx(0.98)


def test_read_wfdb_checks_the_header():
    samples = np.ones((50, 12), dtype=np.int16)
    header, signal = wfdb(samples)
    damaged = bytearray(signal)
    damaged[10] ^= 0x01
    with pytest.raises(ValueError, match="do not match"):
        read_wfdb(header, bytes(damaged))
    with pytest.raises(ValueError, match="baseline"):
        read_wfdb(*wfdb(samples, gain="1000.0(5)/mV"))


def test_record_label_ignores_likelihood():
    record = Record(1, 10, "records500/00000/00001_hr", {"CLBBB": 100.0, "SBRAD": 0.0})
    assert record.label("LBBB") and record.label("SB")
    assert not record.label("RBBB")
