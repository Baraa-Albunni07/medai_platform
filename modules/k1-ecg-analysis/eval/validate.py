"""External validation of the K1 model on PTB-XL (folds 9 and 10).

Usage (inside the module image, see EVALUATION.md):
    python -m eval.validate <data dir> <results dir> [--workers 4] [--limit N]

<data dir> holds the local copy of PTB-XL (downloaded on the first run, about
530 MB for the two folds at 500 Hz, every file checked against PTB-XL's
SHA256SUMS.txt, whose own SHA-256 is pinned below). The model files come
from K1_MODEL_DIR (default /models), as in the service.

For every recording the same path as in the service, without occlusion:
model input (resampled to 400 Hz), the six probabilities, the measured heart
rate and RR variation (summarize.py derives the cross-check hints from
them with the current rules). Writes
<results dir>/predictions.csv (one row per recording, no signal data) and
<results dir>/run.json (model, thresholds, data, date); summarize.py turns
them into the metrics.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from app.model import LABELS, OnnxModel
from app.rhythm import measure_rhythm
from app.signal import model_input
from eval import ptbxl

SHA256SUMS = "b7224b92b341511ec3ceb13dc6652079b2c36a06504bcb49506f157f51dc695d"
BATCH = 32


def prepare(folder: Path) -> tuple[list[ptbxl.Record], dict[str, str]]:
    folder.mkdir(parents=True, exist_ok=True)
    sums_path = folder / "SHA256SUMS.txt"
    if not sums_path.exists():
        sums_path.write_bytes(ptbxl._fetch(f"{ptbxl.BASE}/SHA256SUMS.txt"))
    if hashlib.sha256(sums_path.read_bytes()).hexdigest() != SHA256SUMS:
        sys.exit(f"{sums_path} is not PTB-XL 1.0.3's SHA256SUMS.txt")
    sums = ptbxl.read_checksums(folder)
    ptbxl.ensure_file(folder, "ptbxl_database.csv", sums["ptbxl_database.csv"])
    records = [r for r in ptbxl.read_index(folder) if r.fold in ptbxl.VALIDATION_FOLDS]
    return sorted(records, key=lambda r: r.ecg_id), sums


def download_all(folder: Path, records: list[ptbxl.Record], sums: dict, workers: int) -> None:
    missing = [r for r in records if not (folder / f"{r.path}.dat").exists()]
    print(f"{len(records)} recordings, {len(missing)} to download", flush=True)

    def fetch(record: ptbxl.Record) -> None:
        for ext in (".hea", ".dat"):
            name = f"{record.path}{ext}"
            ptbxl.ensure_file(folder, name, sums[name])

    with ThreadPoolExecutor(workers) as pool:
        for done, _ in enumerate(pool.map(fetch, missing), start=1):
            if done % 200 == 0:
                print(f"  downloaded {done}/{len(missing)}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    records, sums = prepare(args.data)
    records = records[: args.limit] if args.limit else records
    download_all(args.data, records, sums, args.workers)

    model = OnnxModel(os.environ.get("K1_MODEL_DIR", "/models"))
    info = model.info
    args.results.mkdir(parents=True, exist_ok=True)
    columns = ["ecg_id", "fold", "statements"]
    columns += [f"label_{c}" for c in LABELS] + [f"p_{c}" for c in LABELS]
    columns += ["heart_rate", "rr_variation", "beats"]
    unreadable = []
    with open(args.results / "predictions.csv", "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(columns)
        for start in range(0, len(records), BATCH):
            chunk, ecgs = [], []
            for record in records[start : start + BATCH]:
                try:
                    ecgs.append(ptbxl.load(args.data, record, sums))
                    chunk.append(record)
                except ValueError as err:
                    unreadable.append({"ecg_id": record.ecg_id, "reason": str(err)})
            if not chunk:
                continue
            x = np.stack(
                [model_input(e, info.leads, info.sampling_rate, info.length) for e in ecgs]
            )
            probabilities = model.predict(x)
            for record, ecg, p in zip(chunk, ecgs, probabilities, strict=True):
                rhythm = measure_rhythm(ecg)
                writer.writerow(
                    [record.ecg_id, record.fold, " ".join(sorted(record.statements))]
                    + [int(record.label(c)) for c in LABELS]
                    + [f"{float(v):.5f}" for v in p]
                    + [
                        "" if rhythm.heart_rate is None else rhythm.heart_rate,
                        "" if rhythm.rr_variation is None else rhythm.rr_variation,
                        len(rhythm.r_peaks),
                    ]
                )
            print(f"  analysed {start + len(chunk)}/{len(records)}", flush=True)

    run = {
        "date": datetime.now(UTC).date().isoformat(),
        "dataset": "PTB-XL 1.0.3 (doi:10.13026/kfzx-aw45), CC BY 4.0",
        "folds": sorted(ptbxl.VALIDATION_FOLDS),
        "recordings": len(records),
        "unreadable": unreadable,
        "model": {"name": info.name, "version": info.version, "weights": info.weights},
        "labels": LABELS,
        "thresholds": info.thresholds,
        "label_statements": ptbxl.FINDINGS,
    }
    (args.results / "run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    print(f"done: {len(records) - len(unreadable)} analysed, {len(unreadable)} unreadable")


if __name__ == "__main__":
    main()
