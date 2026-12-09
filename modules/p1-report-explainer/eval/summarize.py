"""Turn the raw evaluation results (JSON) into the tables of EVALUATION.md.

python -m eval.summarize eval/results/2026-12-09.json
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter

PANELS = {
    "51990-0": "Basic metabolic panel",
    "58410-2": "Blood count",
    "57698-3": "Lipid panel",
    "24323-8": "Comprehensive metabolic panel",
}
LANGUAGE_NAMES = {"en": "English", "tr": "Turkish", "ar": "Arabic", "uk": "Ukrainian"}
REASONS = {
    "number": "number wrong or new, or measured value missing",
    "flag": "within/above/below word does not match the computed flag",
    "diagnosis": "diagnosis or cause word",
    "advice": "advice on medication, treatment or diet",
    "source": "source missing or unknown",
    "script": "wrong script or not translated",
    "missing": "sentence missing",
    "unexplained": "value outside its range left unexplained",
    "format": "invalid answer format",
    "error": "technical error of the model server",
    "other": "other",
}


def pct(part: int, whole: int) -> str:
    return f"{part}/{whole} ({100 * part / whole:.0f} %)" if whole else "–"


def median(values: list[float]) -> str:
    return f"{statistics.median(values):.1f}" if values else "–"


def german_table(rows: list[dict]) -> list[str]:
    lines = [
        "| Panel | Reports | accepted | values outside range | explained | sentences removed | sentences per report (median) | words per sentence (median) | Flesch-Amstad (median) | seconds (median) |",
        "| ----- | ------: | -------: | -------------------: | --------: | ----------------: | ----------------------------: | --------------------------: | ---------------------: | ---------------: |",
    ]
    groups = [(PANELS[code], [r for r in rows if r["panel"] == code]) for code in PANELS]
    groups.append(("**All**", rows))
    for name, group in groups:
        ok = [r for r in group if r["accepted"]]
        abnormal = sum(r["abnormal"] for r in ok)
        explained = sum(r["abnormal"] for r in ok if r.get("abnormal_explained"))
        removed = sum(len(r["removed"]) for r in ok)
        sentences = sum(r["sentences"] for r in ok)
        lines.append(
            f"| {name} | {len(group)} | {pct(len(ok), len(group))} | {abnormal} | {pct(explained, abnormal)} | "
            f"{removed} of {sentences + removed} | {median([r['sentences'] for r in ok])} | "
            f"{median([r['words_per_sentence'] for r in ok])} | "
            f"{median([r['flesch_amstad'] for r in ok if r['flesch_amstad'] is not None])} | "
            f"{median([r['seconds'] for r in group])} |"
        )
    return lines


def translation_table(rows: list[dict]) -> list[str]:
    lines = [
        "| Language | Translations | accepted | sentences kept | sentences removed | seconds (median) |",
        "| -------- | -----------: | -------: | -------------: | ----------------: | ---------------: |",
    ]
    for code, name in LANGUAGE_NAMES.items():
        group = [r for r in rows if r["language"] == code]
        ok = [r for r in group if r["accepted"]]
        kept = sum(r["sentences"] for r in ok)
        removed = sum(len(r["removed"]) for r in ok)
        lines.append(
            f"| {name} | {len(group)} | {pct(len(ok), len(group))} | {kept} | {removed} | "
            f"{median([r['seconds'] for r in group])} |"
        )
    return lines


def reasons_table(rows: list[dict], title: str) -> list[str]:
    counts: Counter[str] = Counter()
    for row in rows:
        for removed in row.get("removed") or []:
            counts.update(removed["categories"])
        if not row["accepted"]:
            counts.update(f"rejected:{c}" for c in set(row.get("categories") or []))
    lines = [f"| {title} | Count |", "| ---- | -----: |"]
    for key, count in counts.most_common():
        rejected = key.startswith("rejected:")
        name = REASONS[key.removeprefix("rejected:")]
        lines.append(f"| {'whole text rejected: ' if rejected else ''}{name} | {count} |")
    return lines


def main(path: str) -> None:
    data = json.load(open(path, encoding="utf-8"))
    out = [
        f"Model: `{data['model']['name']}` ({data['model']['version']}), run {data['started']} to {data['finished']}.",
        "",
        "### German explanations",
        "",
        *german_table(data["german"]),
        "",
        *reasons_table(data["german"], "Reasons for removed sentences / rejections (German)"),
        "",
        "### Translations",
        "",
        *translation_table(data["translations"]),
        "",
        *reasons_table(data["translations"], "Reasons (translations)"),
    ]
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
