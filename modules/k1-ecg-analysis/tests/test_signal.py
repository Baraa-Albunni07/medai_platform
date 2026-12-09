"""Reading the FHIR ECG and preparing the model input."""

import numpy as np
import pytest

from app.signal import EcgDataError, model_input, read_ecg
from tests.conftest import ecg_observation

ORDER = ["I", "II", "III", "aVL", "aVF", "aVR", "V1", "V2", "V3", "V4", "V5", "V6"]


def test_reads_twelve_leads_in_mv():
    ecg = read_ecg(ecg_observation())
    assert ecg.rate == 500
    assert ecg.seconds == 10
    assert set(ecg.leads) == set(ORDER)
    # lead III (index 2 in the stored order) has a constant of 200 raw = 0.2 mV
    assert np.median(ecg.leads["III"]) == pytest.approx(0.2)


def test_model_input_resamples_pads_and_orders_leads():
    x = model_input(read_ecg(ecg_observation()), ORDER, rate=400, length=4096)
    assert x.shape == (4096, 12)
    assert x.dtype == np.float32
    # 10 s at 400 Hz = 4000 samples, 48 zeros on each side
    assert np.all(x[:48] == 0) and np.all(x[-48:] == 0)
    assert np.all(x[48:4048, 1] != 0)
    # aVR (stored 4th, constant 0.3 mV) is the model's 6th channel; aVL (0.4) the 4th
    assert np.median(x[48:4048, 5]) == pytest.approx(0.3, abs=1e-3)
    assert np.median(x[48:4048, 3]) == pytest.approx(0.4, abs=1e-3)


def test_resampling_keeps_the_timing_of_beats():
    x = model_input(read_ecg(ecg_observation()), ORDER, rate=400, length=4096)
    lead = x[48:4048, 0]
    peaks = [
        i
        for i in range(1, len(lead) - 1)
        if lead[i] > 0.5 and lead[i] >= lead[i - 1] and lead[i] > lead[i + 1]
    ]
    # spikes every 0.8 s = 320 samples at 400 Hz
    assert np.allclose(np.diff(peaks), 320, atol=1)


def test_longer_recordings_are_cut_in_the_middle():
    x = model_input(read_ecg(ecg_observation(n=6000)), ORDER, rate=400, length=4096)
    assert x.shape == (4096, 12)
    assert np.all(x[:, 1] != 0)


def test_missing_lead_is_rejected():
    obs = ecg_observation()
    obs["component"] = obs["component"][:-1]
    with pytest.raises(EcgDataError, match="V6"):
        read_ecg(obs)


def test_mixed_sampling_rates_are_rejected():
    obs = ecg_observation()
    obs["component"][3]["valueSampledData"]["period"] = 4
    with pytest.raises(EcgDataError, match="Abtastrate"):
        read_ecg(obs)


def test_unreadable_samples_are_rejected():
    obs = ecg_observation()
    obs["component"][0]["valueSampledData"]["data"] = "1 2 E 4"
    with pytest.raises(EcgDataError, match="nicht lesbar"):
        read_ecg(obs)


def test_other_observations_are_no_ecg():
    obs = ecg_observation()
    obs["code"] = {"coding": [{"system": "http://loinc.org", "code": "8867-4"}]}
    with pytest.raises(EcgDataError, match="kein EKG"):
        read_ecg(obs)
