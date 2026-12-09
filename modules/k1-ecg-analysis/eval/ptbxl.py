"""PTB-XL 1.0.3 (Wagner et al., Sci Data 7:154, 2020; PhysioNet, CC BY 4.0):
index, labels, download with SHA-256 check, and the 500 Hz WFDB records as
`Ecg` (the same object the service builds from a FHIR Observation).
"""

from __future__ import annotations

import ast
import csv
import hashlib
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.signal import Ecg

BASE = "https://physionet.org/files/ptb-xl/1.0.3"
# PTB-XL statement -> label of the K1 model output it corresponds to
FINDINGS = {
    "1dAVb": "1AVB",
    "RBBB": "CRBBB",
    "LBBB": "CLBBB",
    "SB": "SBRAD",
    "AF": "AFIB",
    "ST": "STACH",
}
# Folds 9 and 10: labels checked by at least one cardiologist; recommended by
# the PTB-XL authors as validation and test set.
VALIDATION_FOLDS = {9, 10}
WFDB_LEADS = {
    "I": "I", "II": "II", "III": "III", "AVR": "aVR", "AVL": "aVL", "AVF": "aVF",
    "V1": "V1", "V2": "V2", "V3": "V3", "V4": "V4", "V5": "V5", "V6": "V6",
}  # fmt: skip


@dataclass(frozen=True)
class Record:
    ecg_id: int
    fold: int
    path: str  # e.g. records500/00000/00001_hr (without extension)
    statements: dict[str, float]  # SCP-ECG code -> likelihood (0 = not given)

    def label(self, finding: str) -> bool:
        """Cardiologists' label for a model finding: the statement is present,
        whatever its likelihood (rhythm statements carry none in PTB-XL)."""
        return FINDINGS[finding] in self.statements


def read_index(folder: Path) -> list[Record]:
    rows = csv.DictReader(open(folder / "ptbxl_database.csv", encoding="utf-8"))
    return [
        Record(
            ecg_id=int(row["ecg_id"]),
            fold=int(row["strat_fold"]),
            path=row["filename_hr"],
            statements=ast.literal_eval(row["scp_codes"]),
        )
        for row in rows
    ]


def read_checksums(folder: Path) -> dict[str, str]:
    sums = {}
    for line in open(folder / "SHA256SUMS.txt", encoding="utf-8"):
        digest, name = line.split(maxsplit=1)
        sums[name.strip()] = digest
    return sums


def _fetch(url: str, attempts: int = 4) -> bytes:
    """GET with growing pauses after failures (PhysioNet refuses bursts)."""
    for attempt in range(attempts):
        if attempt:
            time.sleep(10 * attempt)
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt == attempts - 1:
                raise RuntimeError(f"download failed: {url} ({err})") from err
    raise AssertionError("unreachable")


def ensure_file(folder: Path, name: str, sha256: str) -> bytes:
    """The file from the local copy, downloaded first if missing; raises if
    the bytes do not match PTB-XL's published SHA-256."""
    target = folder / name
    if not target.exists():
        data = _fetch(f"{BASE}/{name}")
        if hashlib.sha256(data).hexdigest() != sha256:
            raise RuntimeError(f"checksum mismatch: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(target.suffix + ".part")
        part.write_bytes(data)
        part.replace(target)
        return data
    data = target.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise RuntimeError(f"local file damaged, delete it and run again: {target}")
    return data


def read_wfdb(header: str, signal: bytes) -> Ecg:
    """A PTB-XL WFDB record (format 16: interleaved little-endian int16) in mV.
    Checks the header's first sample and checksum of every lead."""
    lines = [line for line in header.splitlines() if line and not line.startswith("#")]
    _, n_signals, rate, n_samples = lines[0].split()[:4]
    n, length = int(n_signals), int(n_samples)
    values = np.frombuffer(signal, dtype="<i2", count=n * length).reshape(length, n)
    leads = {}
    for index, spec in enumerate(line.split() for line in lines[1 : 1 + n]):
        if spec[1] != "16":
            raise ValueError(f"unsupported WFDB format {spec[1]}")
        gain_text = spec[2].split("/")[0]
        if "(" in gain_text and "(0)" not in gain_text:
            raise ValueError("non-zero baseline")
        gain = float(gain_text.split("(")[0])
        samples = values[:, index].astype(np.int64)
        if samples[0] != int(spec[5]) or samples.sum() % 65536 != int(spec[6]) % 65536:
            raise ValueError(f"lead {spec[-1]}: samples do not match the header")
        leads[WFDB_LEADS[spec[-1].upper()]] = samples / gain
    if set(leads) != set(WFDB_LEADS.values()):
        raise ValueError(f"unexpected leads {sorted(leads)}")
    return Ecg(leads=leads, rate=float(rate))


def load(folder: Path, record: Record, sums: dict[str, str]) -> Ecg:
    header = ensure_file(folder, f"{record.path}.hea", sums[f"{record.path}.hea"])
    signal = ensure_file(folder, f"{record.path}.dat", sums[f"{record.path}.dat"])
    return read_wfdb(header.decode("ascii"), signal)
