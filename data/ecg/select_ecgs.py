"""Choose the PTB-XL recordings that are shown in the record (demo).

Usage:
    python select_ecgs.py <dir with ptbxl_database.csv and SHA256SUMS.txt> > manifest.json

Rules (deterministic, lowest ecg_id first):
  - test fold 10, labels checked by a cardiologist (validated_by_human),
    no electrode problems, no pacemaker, no noise or baseline drift noted,
    adult with a known age (PTB-XL writes 300 for 90 and older);
  - 7 recordings for each of the six findings the K1 model reports
    (1st-degree AV block, right / left bundle branch block, sinus bradycardia,
    atrial fibrillation, sinus tachycardia) and none of the other five
    findings, plus 8 normal recordings in sinus rhythm: 50 recordings.
    Diagnostic labels must be certain (likelihood 100); rhythm labels
    (AFIB, SBRAD, STACH, SR) carry no likelihood in PTB-XL (always 0).

The manifest keeps the cardiologist's labels and report, and the SHA-256 of
every file, so the import can check what it downloads.
Standard library only.
"""

from __future__ import annotations

import ast
import csv
import json
import sys
from pathlib import Path

# PTB-XL code -> label of the K1 model output it corresponds to
FINDINGS = {
    "1AVB": "1dAVb",
    "CRBBB": "RBBB",
    "CLBBB": "LBBB",
    "SBRAD": "SB",
    "AFIB": "AF",
    "STACH": "ST",
}
RHYTHM = {"AFIB", "SBRAD", "STACH", "SR"}
PER_FINDING = 7
NORMAL = 8
BASE = "https://physionet.org/files/ptb-xl/1.0.3"


def usable(row: dict) -> bool:
    if row["strat_fold"] != "10" or row["validated_by_human"] != "True":
        return False
    if any(row[k] for k in ("electrodes_problems", "pacemaker", "burst_noise", "static_noise", "baseline_drift")):
        return False
    age = float(row["age"]) if row["age"] else None
    return age is not None and 18 <= age <= 89


def main(folder: str) -> None:
    root = Path(folder)
    rows = list(csv.DictReader(open(root / "ptbxl_database.csv", encoding="utf-8")))
    sums = {}
    for line in open(root / "SHA256SUMS.txt", encoding="utf-8"):
        digest, name = line.split(maxsplit=1)
        sums[name.strip()] = digest

    chosen: list[tuple[str, dict, dict]] = []
    for code in [*FINDINGS, "NORM"]:
        wanted = NORMAL if code == "NORM" else PER_FINDING
        picked = 0
        for row in sorted(rows, key=lambda r: int(r["ecg_id"])):
            scp = ast.literal_eval(row["scp_codes"])
            others = set(FINDINGS) - {code}
            if not usable(row) or code not in scp or others & set(scp):
                continue
            if code not in RHYTHM and scp[code] != 100.0:
                continue
            if code == "NORM" and "SR" not in scp:
                continue
            chosen.append((code, row, scp))
            picked += 1
            if picked == wanted:
                break
        if picked < wanted:
            sys.exit(f"only {picked} recordings for {code}")

    recordings = []
    for code, row, scp in chosen:
        name = row["filename_hr"]
        recordings.append(
            {
                "ecg_id": int(row["ecg_id"]),
                "group": FINDINGS.get(code, "normal"),
                "age": int(float(row["age"])),
                "sex": "M" if row["sex"] == "0" else "F",
                "recording_date": row["recording_date"],
                "report": row["report"].strip(),
                "scp_codes": scp,
                "files": {
                    ext: {"url": f"{BASE}/{name}.{ext}", "sha256": sums[f"{name}.{ext}"]}
                    for ext in ("hea", "dat")
                },
            }
        )

    manifest = {
        "dataset": "PTB-XL, a large publicly available electrocardiography dataset, version 1.0.3",
        "dataset_uri": "https://doi.org/10.13026/kfzx-aw45",
        "license": "Creative Commons Attribution 4.0 International",
        "license_uri": "https://creativecommons.org/licenses/by/4.0/",
        "citation": (
            "Wagner P, Strodthoff N, Bousseljot R-D, Kreiseler D, Lunze FI, Samek W, Schaeffter T. "
            "PTB-XL, a large publicly available electrocardiography dataset. Scientific Data 7, 154 (2020)."
        ),
        "note": (
            "De-identified 12-lead ECGs (10 s, 500 Hz) of real people, labelled by cardiologists. "
            "Selected by data/ecg/select_ecgs.py; linked to synthetic patients as a labelled demo assignment."
        ),
        "recordings": recordings,
    }
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
