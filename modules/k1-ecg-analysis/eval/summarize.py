"""Metrics of the external validation from predictions.csv and run.json.

Usage:
    python -m eval.summarize <results dir>

Writes <results dir>/summary.json and prints the Markdown tables used in
EVALUATION.md. Ground truth: the PTB-XL statement of each finding is present
(see eval/ptbxl.py). Thresholds: the model authors' (run.json). The
cross-check hints are derived here from the measured rate and RR variation
with the rules in app/rhythm.py as they are now, per fold: rules were
chosen on fold 9, fold 10 is the check.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from app.model import LABEL_TEXT
from app.rhythm import (
    AF_BUT_REGULAR,
    BRADYCARDIA_BELOW,
    FAST_NOT_ST,
    HINT_KINDS,
    MARKED_BRADYCARDIA_BELOW,
    REGULAR_BELOW,
    SB_BUT_RATE,
    SLOW_NOT_SB,
    ST_BUT_RATE,
    TACHYCARDIA_ABOVE,
    UNMEASURED,
    Rhythm,
    hint_kinds,
)
from eval.metrics import counts, evaluate, rates

# Ribeiro et al. 2020, Table 2 (DNN on their test set: 827 ECGs, CODE study)
PAPER = {
    "1dAVb": {"ppv": 0.867, "sensitivity": 0.929, "specificity": 0.995, "f1": 0.897},
    "RBBB": {"ppv": 0.895, "sensitivity": 1.000, "specificity": 0.995, "f1": 0.944},
    "LBBB": {"ppv": 1.000, "sensitivity": 1.000, "specificity": 1.000, "f1": 1.000},
    "SB": {"ppv": 0.833, "sensitivity": 0.938, "specificity": 0.996, "f1": 0.882},
    "AF": {"ppv": 1.000, "sensitivity": 0.769, "specificity": 1.000, "f1": 0.870},
    "ST": {"ppv": 0.947, "sensitivity": 0.973, "specificity": 0.997, "f1": 0.960},
}
# hint kind -> (finding it questions, the hint is right when the label is ...)
HINT_CHECKS = {
    SB_BUT_RATE: ("SB", False),  # model says SB, label says no SB
    SLOW_NOT_SB: ("SB", True),  # model misses SB, label says SB
    ST_BUT_RATE: ("ST", False),
    FAST_NOT_ST: ("ST", True),
    AF_BUT_REGULAR: ("AF", False),
}


def load(folder: Path) -> tuple[dict, dict[str, np.ndarray], list[dict]]:
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader(open(folder / "predictions.csv", encoding="utf-8")))
    columns: dict[str, np.ndarray] = {}
    for c in run["labels"]:
        columns[f"label_{c}"] = np.array([r[f"label_{c}"] == "1" for r in rows])
        columns[f"p_{c}"] = np.array([float(r[f"p_{c}"]) for r in rows])
    columns["rate"] = np.array(
        [float(r["heart_rate"]) if r["heart_rate"] else np.nan for r in rows]
    )
    columns["rr"] = np.array(
        [float(r["rr_variation"]) if r["rr_variation"] else np.nan for r in rows]
    )
    return run, columns, rows


def statements(rows: list[dict], mask: np.ndarray, top: int = 4) -> list[tuple[str, int]]:
    counter: Counter[str] = Counter()
    for row, selected in zip(rows, mask, strict=True):
        if selected:
            counter.update(row["statements"].split())
    return counter.most_common(top)


def share(mask: np.ndarray, of: np.ndarray) -> dict:
    n = int(of.sum())
    k = int((mask & of).sum())
    return {"n": n, "count": k, "share": round(k / n, 4) if n else None}


def hint_stats(kinds: list[set[str]], mask: np.ndarray, col: dict, positive: dict) -> dict:
    """How often each kind of hint fired among the selected recordings, how
    often it matched the label, and how many model errors it caught."""
    stats: dict = {"n": int(mask.sum())}
    for kind in HINT_KINDS:
        fired = np.array([kind in k for k in kinds]) & mask
        entry: dict = {
            "fired": int(fired.sum()),
            "per_100_ecgs": round(100 * fired.sum() / mask.sum(), 2),
        }
        if kind in HINT_CHECKS:
            code, wanted = HINT_CHECKS[kind]
            truth = col[f"label_{code}"]
            right = fired & (truth == wanted)
            # the model errors this kind of hint is meant to catch
            errors = mask & ((positive[code] & ~truth) if not wanted else (~positive[code] & truth))
            entry["right"] = int(right.sum())
            entry["right_share"] = round(right.sum() / fired.sum(), 4) if fired.any() else None
            entry["model_errors"] = int(errors.sum())
            entry["errors_caught"] = int((fired & errors).sum())
        stats[kind] = entry
    any_hint = np.array([bool(k - {UNMEASURED}) for k in kinds]) & mask
    stats["any_except_unmeasured"] = {
        "fired": int(any_hint.sum()),
        "per_100_ecgs": round(100 * any_hint.sum() / mask.sum(), 2),
    }
    return stats


def best_threshold(truth: np.ndarray, score: np.ndarray) -> float:
    """The cut-off with the highest F1 (candidates: the scores themselves)."""
    candidates = np.unique(np.round(score, 4))
    f1 = [rates(counts(truth, score > t))["f1"] for t in candidates]
    return float(candidates[int(np.nanargmax(f1))])


def summarize(folder: Path) -> dict:
    run, col, rows = load(folder)
    n = len(rows)
    findings = {}
    for code, threshold in zip(run["labels"], run["thresholds"], strict=True):
        truth, score = col[f"label_{code}"], col[f"p_{code}"]
        predicted = score > threshold
        result = evaluate(truth, score, threshold)
        result["label"] = LABEL_TEXT[code]
        result["threshold"] = threshold
        result["paper"] = PAPER[code]
        result["false_positives_labelled"] = statements(rows, predicted & ~truth)
        result["false_negatives_labelled"] = statements(rows, ~predicted & truth)
        findings[code] = result

    rate, rr = col["rate"], col["rr"]
    measured = ~np.isnan(rate)
    sr = np.array(["SR" in r["statements"].split() for r in rows])
    sb, st, af = col["label_SB"], col["label_ST"], col["label_AF"]
    rate_checks = {
        "measured": share(measured, np.ones(n, bool)),
        "sb_below_60": share(rate < BRADYCARDIA_BELOW, sb & measured),
        "st_above_100": share(rate > TACHYCARDIA_ABOVE, st & measured),
        "sr_60_to_100": share(
            (rate >= BRADYCARDIA_BELOW) & (rate <= TACHYCARDIA_ABOVE), sr & measured
        ),
        "af_irregular": share(rr >= REGULAR_BELOW, af & measured),
        "sr_regular": share(rr < REGULAR_BELOW, sr & measured),
        "rr_variation_median": {
            "af": round(float(np.nanmedian(rr[af])), 3),
            "sr": round(float(np.nanmedian(rr[sr])), 3),
        },
    }

    positive = {
        code: col[f"p_{code}"] > t for code, t in zip(run["labels"], run["thresholds"], strict=True)
    }
    kinds = [
        set(
            hint_kinds(
                Rhythm([], [], None if np.isnan(rate[i]) else float(rate[i]),
                       None if np.isnan(rr[i]) else float(rr[i])),
                {code: bool(positive[code][i]) for code in positive},
            )
        )
        for i in range(n)
    ]  # fmt: skip
    fold = np.array([int(r["fold"]) for r in rows])
    hints = {
        "all": hint_stats(kinds, np.ones(n, bool), col, positive),
        "fold_9": hint_stats(kinds, fold == 9, col, positive),
        "fold_10": hint_stats(kinds, fold == 10, col, positive),
    }

    # sinus bradycardia by measured rate: where does the model report it?
    model_sb = positive["SB"]
    bands = {}
    for low, high in [(0, 50), (50, 55), (55, 60), (60, 1000)]:
        band = measured & (rate >= low) & (rate < high)
        bands[f"{low}-{high}"] = {
            "ecgs": int(band.sum()),
            "labelled_sb": int((band & sb).sum()),
            "model_sb": int((band & model_sb).sum()),
            "model_sb_of_labelled": int((band & sb & model_sb).sum()),
        }
    rate_checks["sb_by_rate"] = bands
    rate_checks["marked_bradycardia_below"] = MARKED_BRADYCARDIA_BELOW

    # thresholds chosen on fold 9 (best F1), checked on fold 10 against the authors'
    local = {}
    nine, ten = fold == 9, fold == 10
    for code, threshold in zip(run["labels"], run["thresholds"], strict=True):
        truth, score = col[f"label_{code}"], col[f"p_{code}"]
        chosen = best_threshold(truth[nine], score[nine])
        authors = rates(counts(truth[ten], score[ten] > threshold))
        tuned = rates(counts(truth[ten], score[ten] > chosen))
        local[code] = {
            "authors_threshold": threshold,
            "fold_9_threshold": chosen,
            "fold_10_authors": {k: round(v, 4) for k, v in authors.items()},
            "fold_10_fold_9_threshold": {k: round(v, 4) for k, v in tuned.items()},
        }

    summary = {
        "run": {k: run[k] for k in ("date", "dataset", "folds", "recordings", "model")},
        "analysed": n,
        "unreadable": run["unreadable"],
        "findings": findings,
        "rate_checks": rate_checks,
        "hints": hints,
        "local_thresholds": local,
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def _pct(value: float | None) -> str:
    return "–" if value is None or value != value else f"{100 * value:.1f}"


def _ci(metric: dict) -> str:
    low, high = metric["ci95"]
    return f"{_pct(metric['value'])} ({_pct(low)}–{_pct(high)})"


def markdown(summary: dict) -> str:
    lines = [
        "| Finding | Positives | Sensitivity | Specificity | PPV | F1 | AUROC | F1 paper |",
        "| ------- | --------: | ----------- | ----------- | --- | -- | ----- | -------: |",
    ]
    for code, r in summary["findings"].items():
        lines.append(
            f"| {code} | {r['positives']} | {_ci(r['sensitivity'])} | {_ci(r['specificity'])} "
            f"| {_ci(r['ppv'])} | {_ci(r['f1'])} | {_ci(r['auroc'])} | {_pct(r['paper']['f1'])} |"
        )
    lines += ["", "| Finding | TP | FP | FN | False positives labelled | Missed labelled |"]
    lines += ["| ------- | -: | -: | -: | ------------------------ | --------------- |"]
    for code, r in summary["findings"].items():
        fp = ", ".join(f"{s} {k}" for s, k in r["false_positives_labelled"])
        fn = ", ".join(f"{s} {k}" for s, k in r["false_negatives_labelled"])
        lines.append(f"| {code} | {r['tp']} | {r['fp']} | {r['fn']} | {fp} | {fn} |")
    lines += ["", "| Rate check | Count | Share |", "| ---------- | ----: | ----: |"]
    for name, r in summary["rate_checks"].items():
        if isinstance(r, dict) and "share" in r:
            lines.append(f"| {name} | {r['count']}/{r['n']} | {_pct(r['share'])} % |")
    lines += [
        "",
        "| Hint | F9 fired (per 100) | Right | Caught | F10 fired (per 100) | Right | Caught |",
    ]
    lines += ["| ---- | ----: | ----: | ----: | ----: | ----: | ----: |"]
    nine, ten = summary["hints"]["fold_9"], summary["hints"]["fold_10"]
    for kind in [k for k in nine if k != "n"]:
        cells = []
        for r in (nine[kind], ten[kind]):
            cells.append(f"{r['fired']} ({r['per_100_ecgs']})")
            cells.append(f"{r['right']} ({_pct(r['right_share'])} %)" if "right" in r else "–")
            cells.append(f"{r['errors_caught']}/{r['model_errors']}" if "right" in r else "–")
        lines.append(f"| {kind} | " + " | ".join(cells) + " |")
    lines += ["", "| Measured rate | ECGs | Labelled SB | Model SB | Model SB among labelled |"]
    lines += ["| ------------- | ---: | ----------: | -------: | ----------------------: |"]
    for band, r in summary["rate_checks"]["sb_by_rate"].items():
        lines.append(
            f"| {band}/min | {r['ecgs']} | {r['labelled_sb']} | {r['model_sb']} "
            f"| {r['model_sb_of_labelled']} |"
        )
    lines += [
        "",
        "| Finding | Authors | Fold 9 best | F10 sens/PPV/F1, authors | F10 sens/PPV/F1, fold 9 |",
    ]
    lines += ["| ------- | ---: | ---: | --- | --- |"]
    for code, r in summary["local_thresholds"].items():
        a, t = r["fold_10_authors"], r["fold_10_fold_9_threshold"]
        lines.append(
            f"| {code} | {r['authors_threshold']} | {r['fold_9_threshold']} "
            f"| {_pct(a['sensitivity'])} / {_pct(a['ppv'])} / {_pct(a['f1'])} "
            f"| {_pct(t['sensitivity'])} / {_pct(t['ppv'])} / {_pct(t['f1'])} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    print(markdown(summarize(Path(sys.argv[1]))))
