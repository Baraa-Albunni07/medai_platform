# K1 ECG analysis: external validation

How well does the pretrained network of Ribeiro et al. (2020), trained on
Brazilian ECGs, do on German ECGs it never saw? And do the module's own
checks (measured heart rate and RR intervals) catch its mistakes, or do they
only add alarms?

> Public data only (PTB-XL). Evaluated by the developer, a student, **not by
> a cardiologist**. A research prototype, not a medical device. The numbers
> describe this dataset; they are no proof of safety.

## Setup

| | |
| - | - |
| Model | Ribeiro et al., Nat Commun 11, 1760 (2020); weights [Zenodo 3765717](https://doi.org/10.5281/zenodo.3765717) (CC BY 4.0), converted to ONNX (version `119ab53b5511`), ONNX Runtime on the CPU |
| Thresholds | the authors' own (chosen on their data), unchanged: 1dAVb 0.124, RBBB 0.07, LBBB 0.05, SB 0.278, AF 0.39, ST 0.174 |
| Data | [PTB-XL 1.0.3](https://doi.org/10.13026/kfzx-aw45) (CC BY 4.0), folds 9 and 10: **4,381 ECGs**, 12 leads, 500 Hz, 10 s. The PTB-XL authors recommend these folds as validation and test set because a cardiologist checked their labels. Every file checked against PTB-XL's SHA-256 list; none unreadable |
| Ground truth | the PTB-XL statement is present, whatever its likelihood: 1AVB, CRBBB (complete RBBB), CLBBB (complete LBBB), SBRAD, AFIB, STACH |
| Code | the module as committed, the same path as the service (resampling to 400 Hz, model, R-peak detection, hint rules), without the occlusion analysis; nothing is written to FHIR |
| Date | 2026-12-09; download about 45 min, analysis a few minutes on a laptop CPU |

Per-recording results (no signal data, PTB-XL statements included):
[eval/results/predictions.csv](eval/results/predictions.csv), metrics:
[eval/results/summary.json](eval/results/summary.json).
Scripts: [eval/validate.py](eval/validate.py), [eval/summarize.py](eval/summarize.py),
[eval/metrics.py](eval/metrics.py) (plain numpy, tested in `tests/test_eval.py`).

```bash
# in the module image, with the converted model (k1_model volume); PTB-XL is
# downloaded into a Docker volume on the first run (~530 MB)
docker run --rm --user 0 -v "$PWD/modules/k1-ecg-analysis:/app" -v medai_k1_model:/models:ro \
  -v medai_k1_ptbxl:/data -e PYTHONPATH=/app -w /app medai/k1-ecg:dev \
  sh -c "python -m eval.validate /data eval/results && python -m eval.summarize eval/results"
```

Intervals are 95 % percentile bootstrap intervals (2,000 resamples of the
ECGs, fixed seed). Sensitivity: share of labelled cases the model reports.
Specificity: share of the others it leaves alone. PPV (positive predictive
value): share of its reports that match the label; it depends on how common
a finding is. AUROC: how well the probability ranks cases above non-cases,
independent of any threshold.

## Results at the authors' thresholds

| Finding | Cases | Sensitivity | Specificity | PPV | F1 | AUROC | F1 in the paper |
| ------- | ----: | ----------- | ----------- | --- | -- | ----- | --------------: |
| 1st-degree AV block | 159 | 57.2 (49.7–64.8) | 97.8 (97.4–98.2) | 49.5 (42.3–56.6) | 53.1 (46.5–59.2) | 95.8 (94.5–96.9) | 89.7 |
| Right bundle branch block | 109 | 96.3 (92.6–99.2) | 99.0 (98.7–99.2) | 70.5 (63.0–77.2) | 81.4 (75.6–86.1) | 99.6 (99.3–99.8) | 94.4 |
| Left bundle branch block | 108 | 96.3 (92.5–99.1) | 98.1 (97.7–98.5) | 56.2 (49.5–63.2) | 71.0 (65.2–76.7) | 99.5 (99.1–99.8) | 100.0 |
| Sinus bradycardia | 128 | 55.5 (46.4–64.2) | 99.4 (99.1–99.6) | 73.2 (64.0–81.6) | 63.1 (55.4–70.0) | 95.9 (94.2–97.3) | 88.2 |
| Atrial fibrillation | 303 | 81.8 (77.5–86.0) | 98.8 (98.4–99.1) | 82.9 (78.6–87.2) | 82.4 (79.1–85.6) | 98.5 (97.7–99.1) | 87.0 |
| Sinus tachycardia | 165 | 92.7 (88.5–96.6) | 98.5 (98.2–98.9) | 71.2 (65.1–77.0) | 80.5 (76.1–84.7) | 99.0 (98.3–99.5) | 96.0 |

All values in %. "F1 in the paper": the authors' test set, 827 ECGs from the
same Brazilian study the model was trained on (Ribeiro et al. 2020, Table 2).

What the model's false reports and misses were labelled as instead (the four
most frequent PTB-XL statements):

| Finding | Correct | False reports | Missed | False reports labelled | Missed labelled |
| ------- | ------: | ------------: | -----: | ---------------------- | --------------- |
| 1dAVb | 91 | 93 | 68 | SR 67, LPR 25, NORM 25, LVH 23 | SR 46, ASMI 14, ABQRS 14 |
| RBBB | 105 | 44 | 4 | IRBBB 37, SR 21, ASMI 14, RVH 12 | QWAVE 3, ASMI 2, SR 2 |
| LBBB | 104 | 81 | 4 | SR 39, ASMI 31, LAFB 29, PACE 21 | SR 3, ASMI 2, PVC 1 |
| SB | 71 | 26 | 57 | LVH 9, NORM 9, SR 8, ISC_ 7 | NORM 23, IRBBB 7, 1AVB 6 |
| AF | 248 | 51 | 55 | SR 22, PVC 12, ASMI 10, CRBBB 9 | ASMI 25, ABQRS 21, IMI 15 |
| ST | 153 | 62 | 12 | SR 20, ASMI 12, IMI 11, AFIB 10 | PVC 7, NORM 4, ABQRS 4 |

SR sinus rhythm, NORM normal ECG, LPR prolonged PR interval, IRBBB incomplete
right bundle branch block, LAFB left anterior fascicular block, PACE
pacemaker, ASMI/IMI anteroseptal/inferior myocardial infarction, LVH/RVH
left/right ventricular hypertrophy, PVC ventricular premature complex.

## What the numbers say

1. **The ranking transfers, the thresholds do not quite.** The AUROC is
   95.8–99.6 % for all six findings: cases get higher probabilities than
   non-cases, in a different country, decades earlier, on other devices.
   At the authors' thresholds, though, PPV is only 50–83 %: between a third
   and half of the model's reports do not match the label.
2. **Many "false" reports are neighbours by definition.** For RBBB, 37 of 44
   false reports are *incomplete* RBBB, which PTB-XL labels separately. For
   1st-degree AV block, 25 false reports carry "prolonged PR interval", the
   very criterion of the block, without the block being coded. For LBBB, 21
   false reports are pacemaker ECGs: ventricular pacing produces a wide,
   LBBB-like QRS, and the model has no class for it. These are partly label
   conventions, partly real limits; a doctor would see the pacemaker spikes.
3. **Sinus bradycardia means "below about 50/min" to this model.** The
   cardiologists labelled bradycardia mostly below 50/min too, but not only:

   | Measured rate | ECGs | Labelled SB | Model SB | Model SB among labelled |
   | ------------- | ---: | ----------: | -------: | ----------------------: |
   | below 50/min | 126 | 81 | 89 | 69 (85 %) |
   | 50–54/min | 247 | 20 | 8 | 2 |
   | 55–59/min | 417 | 22 | 0 | 0 |
   | 60/min and above | 3,591 | 5 | 0 | 0 |

   So the model misses nearly all bradycardias of 50–59/min (sensitivity
   55.5 %). At the same time, 559 ECGs in sinus rhythm below 60/min carry no
   bradycardia label at all: the definition (below 60/min) and labelling
   practice differ.
4. **Local thresholds help only where the threshold is the problem.**
   Chosen for the best F1 on fold 9 and checked on fold 10:

   | Finding | Authors' threshold | Best on fold 9 | Fold 10, authors' (sens / PPV / F1) | Fold 10, fold-9 threshold |
   | ------- | -----------------: | -------------: | ----------------------------------- | ------------------------- |
   | 1dAVb | 0.124 | 0.130 | 57.0 / 50.0 / 53.2 | 54.4 / 50.6 / 52.4 |
   | RBBB | 0.07 | 0.462 | 100.0 / 69.2 / 81.8 | 85.2 / 79.3 / 82.1 |
   | LBBB | 0.05 | 0.255 | 98.2 / 58.2 / 73.1 | 87.0 / 79.7 / 83.2 |
   | SB | 0.278 | 0.176 | 50.0 / 76.2 / 60.4 | 54.7 / 71.4 / 62.0 |
   | AF | 0.39 | 0.326 | 81.6 / 78.5 / 80.0 | 84.9 / 75.4 / 79.9 |
   | ST | 0.174 | 0.267 | 92.7 / 69.1 / 79.2 | 92.7 / 76.0 / 83.5 |

   LBBB and ST gain clearly (fewer false reports for some missed cases);
   1dAVb, SB and AF do not, so there the difference lies in the definitions
   and labels, not in the cut-off. **The service keeps the authors'
   thresholds**: other thresholds would be a change of the model that needs
   its own validation on data not used to choose them.

## Measured rhythm (code, not AI)

The R-peak detection found a plausible rate on all 4,381 ECGs.

| Check against the labels | Result |
| ------------------------ | -----: |
| Labelled sinus bradycardia measured below 60/min | 123/128 (96.1 %) |
| Labelled sinus tachycardia measured above 100/min | 158/165 (95.8 %) |
| Labelled atrial fibrillation with irregular RR (variation ≥ 5 %) | 299/303 (98.7 %) |
| Sinus rhythm with regular RR (variation < 5 %) | 2,761/3,344 (82.6 %) |
| Sinus rhythm measured at 60–100/min | 2,754/3,344 (82.4 %) |

Median RR variation: atrial fibrillation 0.179, sinus rhythm 0.022. Sinus rhythm is not always regular (sinus arrhythmia,
premature beats), which is why the RR rule only questions an AF report and
never makes one.

## Cross-check hints: caught errors or alarms?

A hint is "right" when the label agrees with the hint (e.g. "model reports
AF, but the RR intervals are regular" and the cardiologists did not label
AF). "Caught" counts the model errors of that kind the hint pointed out.

**Change made because of this validation.** The first version warned
whenever the measured rate was below 60/min and the model reported no
bradycardia. That fired for **680 of 4,381 ECGs (15.5 per 100)** and matched
the label in **7.6 %**: an alarm a doctor would learn to ignore. The limit
for this hint is now **below 50/min**, chosen on fold 9 alone:

| Limit (fold 9) | Fired per 100 ECGs | Right | Missed SB caught |
| -------------- | -----------------: | ----: | ---------------: |
| below 45/min | 0.41 | 56 % | 5/25 |
| below 48/min | 0.50 | 64 % | 7/25 |
| **below 50/min** | **0.92** | **45 %** | **9/25** |
| below 52/min | 2.20 | 25 % | 12/25 |
| below 55/min | 5.22 | 11 % | 13/25 |
| below 60/min | 15.03 | 7 % | 22/25 |

50/min keeps the alarm rare (below one per 100 ECGs), is the region where
the model itself reports bradycardia, and is a round, explainable number.
The price: most bradycardias the model misses lie at 50–59/min and no longer
raise a warning. For them the panel now shows a neutral note next to the
measured rate ("the model reports sinus bradycardia only below about
50/min; judge yourself"), not a warning.

All hints with the current rules, fold 9 (rules chosen) and fold 10 (check):

| Hint | Fold 9 fired (per 100) | Right | Caught | Fold 10 fired (per 100) | Right | Caught |
| ---- | ---------------------: | ----: | -----: | ----------------------: | ----: | -----: |
| Model AF, RR regular | 6 (0.27) | 4 (67 %) | 4/17 | 21 (0.96) | 21 (100 %) | 21/34 |
| Rate below 50/min, no SB reported | 20 (0.92) | 9 (45 %) | 9/25 | 10 (0.45) | 3 (30 %) | 3/32 |
| Rate above 100/min, no ST reported | 26 (1.19) | 2 (8 %) | 2/6 | 11 (0.50) | 3 (27 %) | 3/6 |
| Model ST, rate ≤ 100/min | 1 (0.05) | 0 | 0/28 | 2 (0.09) | 2 (100 %) | 2/34 |
| Model SB, rate ≥ 60/min | 0 | – | 0/16 | 0 | – | 0/10 |
| Rate not measurable | 0 | – | – | 0 | – | – |
| **Any hint** | **53 (2.43)** | | | **44 (2.00)** | | |

- **The AF hint is the useful one:** 25 of 27 times right, and it caught
  half of the model's false AF reports (25/51). The cardiologists labelled
  14 of these 25 as sinus rhythm and 4 as atrial flutter, a regular atrial
  rhythm the model has no class for.
- "Model SB at ≥ 60/min" never fired and "model ST at ≤ 100/min" almost
  never: the model does not contradict the rate definitions in that
  direction. 60 of its 62 tachycardia false reports lie above 100/min, so
  the rate cannot catch them.
- "Rate above 100/min, no ST" is rarely right: of the 37 fast ECGs it
  flagged, the cardiologists labelled 12 plain sinus rhythm without
  tachycardia, 5 atrial flutter and 5 atrial fibrillation (which the model
  missed). It stays because it is rare (0.5–1.2 per 100) and points at a
  rate a doctor should explain.
- Overall burden: **about 2 hints per 100 ECGs** instead of 17.

## Limitations

- **Labels.** PTB-XL statements come from one or two cardiologists, partly
  starting from an automatic initial report; rhythm statements have no
  likelihood. Where model and label disagree, the label can be wrong too.
- **One dataset.** German ECGs recorded 1989–1996 with Schiller devices.
  Other hospitals, devices and populations may give other numbers.
- **The hint rule was chosen on fold 9 of the same dataset.** Fold 10 is a
  check against overfitting, not an independent external validation.
- **Statistics.** The bootstrap resamples ECGs. PTB-XL keeps each patient
  in one fold, but a patient can have several ECGs within a fold, so the
  intervals are slightly too narrow.
- The 50 demo ECGs in the record come from fold 10. They were chosen by
  their labels, not by the model's output.
- The comparison with the paper is indirect: different data, labels and
  prevalence. It shows how much is lost when a model leaves the population
  it was trained on, which is why this validation exists.
