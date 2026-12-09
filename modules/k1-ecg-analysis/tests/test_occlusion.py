"""Occlusion analysis with the fake model, whose class k depends only on the
model's input channel k: hiding that channel must lower class k, nothing else."""

import numpy as np
import pytest

from app.model import FakeModel
from app.occlusion import occlude
from app.signal import model_input, read_ecg
from tests.conftest import ecg_observation


@pytest.fixture
def x() -> np.ndarray:
    model = FakeModel()
    info = model.info
    return model_input(read_ecg(ecg_observation()), info.leads, info.sampling_rate, info.length)


def test_hiding_a_lead_lowers_only_the_finding_that_uses_it(x):
    occ = occlude(FakeModel(), x, seconds=10)
    assert occ.base.shape == (6,)
    assert occ.leads.shape == (12, 6)
    for k in range(6):
        assert occ.leads[k, k] > 0
        others = np.delete(occ.leads[:, k], k)
        assert np.allclose(others, 0, atol=1e-6)
    assert np.allclose(occ.base, FakeModel().predict(x[None])[0], atol=1e-6)


def test_segments_cover_the_recording_not_the_padding(x):
    occ = occlude(FakeModel(), x, seconds=10, segment_s=1.0)
    assert occ.segments.shape == (12, 10, 6)
    assert occ.segment_seconds == 1.0
    # every second of channel 0 carries signal, so every segment matters for class 0
    assert np.all(occ.segments[0, :, 0] > 0)
    assert np.allclose(occ.segments[6:, :, :], 0, atol=1e-6)


def test_shorter_recording_gets_fewer_segments():
    model = FakeModel()
    info = model.info
    ecg = read_ecg(ecg_observation(n=2500))  # 5 s
    x = model_input(ecg, info.leads, info.sampling_rate, info.length)
    assert occlude(model, x, seconds=ecg.seconds).segments.shape == (12, 5, 6)
