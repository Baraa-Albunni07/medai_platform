"""What the model's result depends on: occlusion analysis.

One part of the ECG at a time is replaced by zeros (the value the model saw
as padding during training), and the model is run again. The drop in a
finding's probability says how much the model relied on that part:

  - each whole lead (12 runs), and
  - each lead in one-second segments (12 x 10 runs for a 10-s ECG).

All runs go to the model as one batch. A positive value means the part
supported the finding (hiding it lowers the probability), a negative value
that it spoke against it. This shows what the model reacts to; it is not a
medical explanation, and parts can matter together in ways single
occlusions do not show (Zeiler and Fergus, ECCV 2014).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from app.model import Model

BATCH = 32


@dataclass(frozen=True)
class Occlusion:
    base: np.ndarray  # (6,) probabilities of the full ECG
    leads: np.ndarray  # (12, 6) drop when a whole lead is hidden
    segments: np.ndarray  # (12, S, 6) drop when one second of one lead is hidden
    segment_seconds: float  # length of one segment in the original recording


def occlude(model: Model, x: np.ndarray, seconds: float, segment_s: float = 1.0) -> Occlusion:
    """x: model input (length, 12) with the recording centred and zero-padded;
    `seconds`: duration of the recording within x."""
    length, n_leads = x.shape
    rate = model.info.sampling_rate
    used = min(length, round(seconds * rate))
    start = (length - used) // 2
    n_segments = math.ceil(used / (segment_s * rate))

    batch = [x]
    for lead in range(n_leads):
        hidden = x.copy()
        hidden[:, lead] = 0
        batch.append(hidden)
    for lead in range(n_leads):
        for s in range(n_segments):
            hidden = x.copy()
            a = start + round(s * segment_s * rate)
            b = min(start + used, start + round((s + 1) * segment_s * rate))
            hidden[a:b, lead] = 0
            batch.append(hidden)

    stacked = np.stack(batch).astype(np.float32)
    out = np.concatenate(
        [model.predict(stacked[i : i + BATCH]) for i in range(0, len(stacked), BATCH)]
    )
    base = out[0]
    drop = base[None, :] - out[1:]
    return Occlusion(
        base=base,
        leads=drop[:n_leads],
        segments=drop[n_leads:].reshape(n_leads, n_segments, -1),
        segment_seconds=segment_s,
    )
