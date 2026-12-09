"""Heart rate from R peaks, and the cross-check against the model."""

import numpy as np
import pytest

from app.rhythm import Rhythm, cross_check, hint_kinds, measure_rhythm
from app.signal import Ecg

RATE = 500
NAMES = ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"]


def synthetic(beats_s: list[float], seconds: float = 10, noise: float = 0.02, seed: int = 0) -> Ecg:
    """12 leads with a QRS-like spike (about 40 ms wide) at each beat time,
    a slow baseline wave, a broad T wave and some noise; amplitudes and
    polarity differ per lead, as in a real ECG."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * RATE)) / RATE
    qrs = sum(np.exp(-(((t - b) / 0.012) ** 2)) for b in beats_s)
    twave = sum(0.3 * np.exp(-(((t - b - 0.3) / 0.06) ** 2)) for b in beats_s)
    leads = {}
    for i, name in enumerate(NAMES):
        sign = -1 if name in ("aVR", "V1") else 1
        gain = 0.4 + 0.15 * i
        baseline = 0.2 * np.sin(2 * np.pi * 0.2 * t + i)
        leads[name] = sign * gain * (qrs + twave) + baseline + noise * rng.standard_normal(len(t))
    return Ecg(leads, RATE)


@pytest.mark.parametrize("bpm", [45, 75, 130])
def test_regular_rhythm_gives_the_rate(bpm):
    rr = 60 / bpm
    rhythm = measure_rhythm(synthetic(list(np.arange(0.3, 10, rr))))
    assert rhythm.heart_rate == pytest.approx(bpm, abs=1)
    assert rhythm.rr_variation is not None and rhythm.rr_variation < 0.02
    assert len(rhythm.rr_ms) == len(rhythm.r_peaks) - 1


def test_r_peaks_are_found_at_the_beats():
    beats = [0.5, 1.4, 2.3, 3.2, 4.1, 5.0, 5.9, 6.8, 7.7, 8.6, 9.5]
    rhythm = measure_rhythm(synthetic(beats))
    assert len(rhythm.r_peaks) == len(beats)
    assert np.allclose(rhythm.r_peaks, beats, atol=0.02)


def test_irregular_rhythm_has_high_rr_variation():
    rng = np.random.default_rng(1)
    beats = list(np.cumsum(rng.uniform(0.45, 1.1, size=14)))
    beats = [b for b in beats if b < 9.8]
    rhythm = measure_rhythm(synthetic(beats))
    assert rhythm.measured
    assert rhythm.rr_variation is not None and rhythm.rr_variation > 0.15


def test_flat_or_too_few_beats_is_not_measured():
    flat = Ecg({name: np.zeros(5000) for name in NAMES}, RATE)
    assert not measure_rhythm(flat).measured
    assert not measure_rhythm(synthetic([2.0, 6.0])).measured


def rhythm_at(rate: float) -> Rhythm:
    return Rhythm(r_peaks=[], rr_ms=[], heart_rate=rate, rr_variation=0.01)


NONE = {"SB": False, "AF": False, "ST": False}


def test_agreeing_model_and_rate_give_no_hints():
    assert cross_check(rhythm_at(72), NONE) == []
    assert cross_check(rhythm_at(48), {**NONE, "SB": True}) == []
    assert cross_check(rhythm_at(118), {**NONE, "ST": True}) == []


def test_disagreements_are_pointed_out():
    [hint] = cross_check(rhythm_at(72), {**NONE, "SB": True})
    assert "Sinusbradykardie" in hint and "72/min" in hint
    [hint] = cross_check(rhythm_at(48), NONE)
    assert "unter 50/min" in hint
    [hint] = cross_check(rhythm_at(90), {**NONE, "ST": True})
    assert "Sinustachykardie" in hint
    [hint] = cross_check(rhythm_at(120), NONE)
    assert "über 100/min" in hint


def rhythm_irregular(rate: float) -> Rhythm:
    return Rhythm(r_peaks=[], rr_ms=[], heart_rate=rate, rr_variation=0.2)


def test_atrial_fibrillation_explains_a_fast_or_slow_rate():
    assert cross_check(rhythm_irregular(120), {**NONE, "AF": True}) == []
    assert cross_check(rhythm_irregular(50), {**NONE, "AF": True}) == []


def test_atrial_fibrillation_with_regular_rr_is_pointed_out():
    [hint] = cross_check(rhythm_at(80), {**NONE, "AF": True})
    assert "Vorhofflimmern" in hint and "regelmäßig" in hint and "(Variation 1,0 %)." in hint


def test_unmeasured_rate_says_so():
    [hint] = cross_check(Rhythm([], [], None, None), NONE)
    assert "nicht messbar" in hint


def test_hint_kinds_name_each_disagreement():
    assert hint_kinds(rhythm_at(72), {**NONE, "SB": True}) == ["sb_but_rate"]
    assert hint_kinds(rhythm_at(48), NONE) == ["slow_not_sb"]
    assert hint_kinds(rhythm_at(90), {**NONE, "ST": True}) == ["st_but_rate"]
    assert hint_kinds(rhythm_at(120), NONE) == ["fast_not_st"]
    assert hint_kinds(rhythm_at(80), {**NONE, "AF": True}) == ["af_but_regular"]
    assert hint_kinds(Rhythm([], [], None, None), NONE) == ["unmeasured"]


def test_mild_slow_rate_without_bradycardia_finding_gives_no_hint():
    # 50-59/min: shown as measured rate, not as a hint (see MARKED_BRADYCARDIA_BELOW)
    assert cross_check(rhythm_at(56), NONE) == []
    assert cross_check(rhythm_at(50), NONE) == []
