"""Heart rate and RR intervals measured by code, not by the model.

QRS detection in the spirit of Pan and Tompkins (IEEE Trans Biomed Eng 32:230,
1985): band-pass 5-15 Hz to bring out the QRS complex, derivative, squaring,
summed over all 12 leads (each scaled to its own amplitude, so one noisy or
flat lead cannot dominate), moving-window integration over 120 ms, then
peaks at least 0.27 s apart (at most 222/min) and above a threshold relative
to the recording's own peaks. The integrated signal has a flat top, so each
peak is then moved to the largest band-passed deflection within the window
(otherwise the beat times would jitter by +-20 ms and inflate the RR spread).

The result is a measurement for the doctor and a cross-check of the model:
sinus bradycardia means a rate below 60/min and sinus tachycardia above
100/min by definition, so the code can point out when model and measurement
disagree. Atrial fibrillation makes the RR intervals irregular, so a nearly
constant RR interval next to an AF finding is pointed out too (the limit is a
plain heuristic: on the demo ECGs, AF had 0.11-0.30, regular sinus rhythm
mostly below 0.04). It does not decide anything itself.

A slow rate WITHOUT a bradycardia finding is only pointed out below 50/min:
in the external validation (EVALUATION.md) the model reported sinus
bradycardia practically only below 50/min, and the PTB-XL cardiologists
rarely labelled 50-59/min as bradycardia either; a hint below 60/min fired
for 15 of 100 ECGs and matched the label in 8 %. The limit was chosen on
fold 9 and checked on fold 10.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks

from app.signal import Ecg

MIN_DISTANCE_S = 0.27
INTEGRATION_S = 0.12
THRESHOLD = 0.3  # share of the 98th percentile of the integrated signal
MIN_BEATS = 4
BRADYCARDIA_BELOW = 60
MARKED_BRADYCARDIA_BELOW = 50  # hint for a slow rate the model did not report
TACHYCARDIA_ABOVE = 100
REGULAR_BELOW = 0.05  # RR coefficient of variation


@dataclass(frozen=True)
class Rhythm:
    r_peaks: list[float]  # seconds
    rr_ms: list[float]
    heart_rate: float | None  # beats per minute from the median RR interval
    rr_variation: float | None  # coefficient of variation of RR (SD / mean)

    @property
    def measured(self) -> bool:
        return self.heart_rate is not None


def _qrs_signals(ecg: Ecg) -> tuple[np.ndarray, np.ndarray]:
    """(integrated energy for detection, summed |band-passed| for timing),
    each lead scaled to its own amplitude."""
    b, a = butter(3, [5, 15], btype="bandpass", fs=ecg.rate)
    n = len(next(iter(ecg.leads.values())))
    energy_sum, deflection_sum = np.zeros(n), np.zeros(n)
    for samples in ecg.leads.values():
        filtered = filtfilt(b, a, samples)
        energy = np.gradient(filtered) ** 2
        scale = np.percentile(energy, 99)
        if scale > 0:
            energy_sum += energy / scale
            deflection_sum += np.abs(filtered) / np.percentile(np.abs(filtered), 99)
    window = max(1, int(INTEGRATION_S * ecg.rate))
    integrated = np.convolve(energy_sum, np.ones(window) / window, mode="same")
    return integrated, deflection_sum


def _refine(peaks: np.ndarray, deflection: np.ndarray, half_window: int) -> np.ndarray:
    refined = [
        max(0, p - half_window)
        + int(np.argmax(deflection[max(0, p - half_window) : p + half_window + 1]))
        for p in peaks
    ]
    return np.array(sorted(set(refined)), dtype=int)


def measure_rhythm(ecg: Ecg) -> Rhythm:
    """R-peak times, RR intervals and heart rate; heart_rate is None when
    fewer than four beats are found or the rate is implausible (25-250/min)."""
    integrated, deflection = _qrs_signals(ecg)
    level = np.percentile(integrated, 98)
    if level <= 0:
        return Rhythm([], [], None, None)
    peaks, _ = find_peaks(
        integrated, height=THRESHOLD * level, distance=int(MIN_DISTANCE_S * ecg.rate)
    )
    peaks = _refine(peaks, deflection, int(INTEGRATION_S * ecg.rate / 2))
    times = [round(float(p / ecg.rate), 3) for p in peaks]
    rr = np.diff(peaks) / ecg.rate * 1000
    if len(peaks) < MIN_BEATS:
        return Rhythm(times, [round(float(v), 1) for v in rr], None, None)
    rate = 60000 / float(np.median(rr))
    if not 25 <= rate <= 250:
        return Rhythm(times, [round(float(v), 1) for v in rr], None, None)
    return Rhythm(
        r_peaks=times,
        rr_ms=[round(float(v), 1) for v in rr],
        heart_rate=round(rate, 1),
        rr_variation=round(float(np.std(rr) / np.mean(rr)), 3),
    )


# Kinds of hints (stable keys, used by the external validation; the texts are for people)
UNMEASURED = "unmeasured"
SB_BUT_RATE = "sb_but_rate"  # model: bradycardia, measured rate >= 60/min
SLOW_NOT_SB = "slow_not_sb"  # measured rate < 50/min, model: neither SB nor AF
ST_BUT_RATE = "st_but_rate"  # model: tachycardia, measured rate <= 100/min
FAST_NOT_ST = "fast_not_st"  # measured rate > 100/min, model: neither ST nor AF
AF_BUT_REGULAR = "af_but_regular"  # model: AF, RR intervals nearly constant
HINT_KINDS = [UNMEASURED, SB_BUT_RATE, SLOW_NOT_SB, ST_BUT_RATE, FAST_NOT_ST, AF_BUT_REGULAR]


def hint_kinds(rhythm: Rhythm, positive: dict[str, bool]) -> list[str]:
    """Where the model's rate-defined findings and the measurement disagree.
    `positive`: model label -> above its threshold."""
    if not rhythm.measured:
        return [UNMEASURED]
    rate = rhythm.heart_rate
    assert rate is not None
    kinds = []
    if positive.get("SB") and rate >= BRADYCARDIA_BELOW:
        kinds.append(SB_BUT_RATE)
    if rate < MARKED_BRADYCARDIA_BELOW and not positive.get("SB") and not positive.get("AF"):
        kinds.append(SLOW_NOT_SB)
    if positive.get("ST") and rate <= TACHYCARDIA_ABOVE:
        kinds.append(ST_BUT_RATE)
    if rate > TACHYCARDIA_ABOVE and not positive.get("ST") and not positive.get("AF"):
        kinds.append(FAST_NOT_ST)
    variation = rhythm.rr_variation
    if positive.get("AF") and variation is not None and variation < REGULAR_BELOW:
        kinds.append(AF_BUT_REGULAR)
    return kinds


def _hint_text(kind: str, rhythm: Rhythm) -> str:
    rate = f"{rhythm.heart_rate:.0f}" if rhythm.heart_rate is not None else ""
    if kind == UNMEASURED:
        return "Herzfrequenz nicht messbar: Bradykardie und Tachykardie nicht gegengeprüft."
    if kind == SB_BUT_RATE:
        return (
            f"Modell meldet Sinusbradykardie, gemessene Frequenz {rate}/min "
            f"(Bradykardie: unter {BRADYCARDIA_BELOW}/min)."
        )
    if kind == SLOW_NOT_SB:
        return (
            f"Gemessene Frequenz {rate}/min liegt unter {MARKED_BRADYCARDIA_BELOW}/min, "
            "das Modell meldet keine Bradykardie."
        )
    if kind == ST_BUT_RATE:
        return (
            f"Modell meldet Sinustachykardie, gemessene Frequenz {rate}/min "
            f"(Tachykardie: über {TACHYCARDIA_ABOVE}/min)."
        )
    if kind == FAST_NOT_ST:
        return (
            f"Gemessene Frequenz {rate}/min liegt über {TACHYCARDIA_ABOVE}/min, "
            "das Modell meldet keine Tachykardie."
        )
    assert kind == AF_BUT_REGULAR and rhythm.rr_variation is not None
    percent = f"{rhythm.rr_variation * 100:.1f}".replace(".", ",")  # German decimal comma
    return (
        "Modell meldet Vorhofflimmern, die RR-Abstände sind aber regelmäßig "
        f"(Variation {percent} %)."
    )


def cross_check(rhythm: Rhythm, positive: dict[str, bool]) -> list[str]:
    """The hints of hint_kinds() as German text for the doctor."""
    return [_hint_text(kind, rhythm) for kind in hint_kinds(rhythm, positive)]
