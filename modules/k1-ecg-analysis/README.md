# K1 ECG analysis

Module of the MedAI platform that assesses 12-lead ECGs with a pretrained
neural network (roadmap K1, done). It reads an ECG through FHIR and
returns the probabilities of six findings, the heart rate measured by code,
hints where model and measurement disagree, and which leads and seconds each
result depended on. It stores the result in FHIR as a preliminary report
that only a doctor can release or discard (in the platform backend).

> Research prototype with public data. Not a medical device, not for
> diagnosis or treatment.

## Model

**Ribeiro AH, Ribeiro MH, Paixão GMM, et al. Automatic diagnosis of the
12-lead ECG using a deep neural network. Nat Commun 11, 1760 (2020).**
[doi:10.1038/s41467-020-15432-4](https://doi.org/10.1038/s41467-020-15432-4)

- A residual network (6.4 million parameters), trained on over two million
  ECGs of the CODE study (Telehealth Network of Minas Gerais, Brazil).
  It never saw PTB-XL, so PTB-XL serves as external validation: see
  [EVALUATION.md](EVALUATION.md) (4,381 ECGs).
- Weights: [doi:10.5281/zenodo.3765717](https://doi.org/10.5281/zenodo.3765717),
  **CC BY 4.0**. Code of the authors: MIT. This project converts the weights
  to ONNX and changes nothing else; it does not redistribute them (each user
  runs the converter, which downloads them).
- Six findings, not mutually exclusive:

  | Code | Finding | Threshold |
  | ---- | ------- | --------: |
  | 1dAVb | 1st-degree AV block (AV-Block I°) | 0.124 |
  | RBBB | right bundle branch block | 0.070 |
  | LBBB | left bundle branch block | 0.050 |
  | SB | sinus bradycardia | 0.278 |
  | AF | atrial fibrillation | 0.390 |
  | ST | sinus tachycardia | 0.174 |

  A finding counts as positive when its probability exceeds the threshold.
  The thresholds are the authors' own, chosen on their validation set to
  maximise F1 (`generate_figures_and_tables.py` in their repository); they
  were **not** tuned on PTB-XL.

## Conversion, checked against the authors

[convert/convert.py](convert/convert.py) runs once in its own container
(TensorFlow 2.15, tf2onnx), so the service itself needs only ONNX Runtime:

```bash
docker compose --profile tools run --rm k1-model   # ~550 MB download, a few minutes
```

1. Downloads the weights and checks the MD5 of the Zenodo record.
2. Converts `model/model.hdf5` (the model of the paper) to ONNX.
3. Keras and ONNX must agree on test input (largest difference here
   1.9e-7).
4. **The ONNX model must reproduce the probabilities the authors published
   for their 827 test ECGs** ([CODE test set](https://doi.org/10.5281/zenodo.3765780),
   `dnn_predicts/model.npy` at a pinned commit). Largest difference here:
   2.1e-7.
5. Writes `ribeiro2020.onnx` (25.7 MB) and `model.json` (source, license,
   checksums, labels, thresholds, input format, measured differences) into
   the `medai_k1_model` volume.

Step 4 also settles two details where the documentation contradicts itself:

| Question | Repository README | What the data show | Used |
| -------- | ----------------- | ------------------ | ---- |
| Lead order | I, II, III, **aVR, aVL, aVF**, V1-V6 | The test-set README says I, II, III, **aVL, aVF, aVR**; in the test data channel 3 equals I - II/2 (aVL), 4 equals II - I/2 (aVF) and 5 equals -(I+II)/2 (aVR), as the Einthoven and Goldberger relations require | aVL, aVF, aVR |
| Unit | "scale 1e-4 V", but also "multiply volts by 1000" | Lead II spans a median 1.8 units from peak to peak, a normal ECG in mV | mV |

With the order from the repository README, aVR and aVF would have been
swapped without any error message.

## Input

[app/signal.py](app/signal.py) reads the FHIR `Observation` (LOINC 11524-6,
one component per lead with `SampledData`, MDC lead codes) and prepares it
as the authors did: values in mV, resampled from 500 to 400 Hz
(polyphase filter), 4000 samples zero-padded on both sides to 4096, leads in
the order above. No filtering: the training tracings also have baseline
offsets and wander.

## Measured rhythm and cross-check

The network gives probabilities, not measurements. [app/rhythm.py](app/rhythm.py)
measures the rhythm with plain signal processing, in the spirit of Pan and
Tompkins (1985): band-pass 5-15 Hz, derivative, squaring, summed over all
12 leads (each scaled to its own amplitude), integration over 120 ms, peaks
at least 0.27 s apart; each peak is then placed on the largest band-passed
deflection, because the integrated signal has a flat top and would make the
beat times jitter by about 20 ms. Result: R-peak times, RR intervals, heart
rate (from the median RR interval) and RR variation (SD / mean). With fewer
than four beats or a rate outside 25-250/min the rate counts as not
measurable, and the response says so.

Three findings have a definition the measurement can check, so the module
returns a hint (German, for the doctor) when they disagree:

| Model | Measurement | Hint |
| ----- | ----------- | ---- |
| sinus bradycardia positive | rate >= 60/min | yes |
| no bradycardia (and no AF) | rate < 50/min | yes |
| sinus tachycardia positive | rate <= 100/min | yes |
| no tachycardia (and no AF) | rate > 100/min | yes |
| atrial fibrillation positive | RR variation < 5 % | yes |

The hints point out a disagreement; they decide nothing. The 5 % limit
came from the 50 demo ECGs; on 4,381 PTB-XL ECGs, 98.7 % of atrial
fibrillation had a variation of at least 5 %, and the AF hint was right 25
of 27 times. The missed-bradycardia hint first fired below 60/min, the
definition; on PTB-XL that meant 15 hints per 100 ECGs, 92 % of them
against the cardiologists' labels, so it now fires below 50/min (chosen on
fold 9, checked on fold 10). For 50-59/min the record shows a neutral note
instead of a warning. All numbers: [EVALUATION.md](EVALUATION.md).

## What the result depended on (occlusion)

[app/occlusion.py](app/occlusion.py) hides one part of the input at a time
(sets it to zero, the value the model saw as padding) and runs the model
again: each whole lead (12 runs) and each lead in one-second segments
(12 x 10 runs), all in batches. The drop of a probability says how much the
model relied on that part; a negative value means the part spoke against
the finding. On the demo ECGs the leads match the textbook ones: V1 for right
bundle branch block, I (and V1, V6) for left bundle branch block, mostly I or II
for AV block. Segment values are small, because a normal ECG repeats the
same beat in every second, so hiding one second loses little; the lead
values say more. This shows what the model reacts to, not why a finding is
medically present.

## Stored in FHIR

`POST /v1/reports` writes one transaction ([app/writeback.py](app/writeback.py));
everything is stored or nothing:

| Resource | Content |
| -------- | ------- |
| `Device` | the model build: name, version (SHA-256 prefix of the ONNX file), link to the weights |
| 6 x `Observation` | one per finding, status `preliminary`: SNOMED CT code and the model's label, probability (`valueQuantity`), the authors' threshold (component), `interpretation` POS or NEG, `device`, `derivedFrom` the ECG |
| `Observation` heart rate | LOINC 8867-4, method "R-peak detection (signal processing, not an AI model)", RR variation as a component; `dataAbsentReason` if not measurable |
| `DiagnosticReport` | status `preliminary`, categories EC and `urn:medai:report-category\|ai-ecg-analysis`, `result` = the 7 Observations, a German `conclusion` (positive findings with probability and threshold, measured rate, hints), `conclusionCode` = the positive findings, and a JSON attachment with everything the UI shows (probabilities, rhythm, hints, occlusion evidence) |
| `Provenance` | targets: report and Observations; agents: the model (author) and the doctor who asked (enterer); sources: the ECG and the weights (DOI) |

The SNOMED CT codes follow the mapping of the PhysioNet/CinC Challenge 2021
([dx_mapping_scored.csv](https://github.com/physionetchallenges/evaluation-2021/blob/main/dx_mapping_scored.csv)),
a public table used for exactly these ECG diagnoses.

The report's `result` lists only these Observations, never the ECG: the
cardiologist's original report (PTB-XL) is the one that points at the
recording, so the record keeps telling the two apart. Releasing (status
`final`, `resultsInterpreter` = the doctor) and discarding
(`entered-in-error`) change the report and all seven Observations together,
with a Provenance of their own; the platform backend does that, doctors only.

## In the record

The *EKG* tab of the patient record (frontend) shows, for doctors, the button
"EKG analysieren" and, for every analysis, the probabilities as bars with the
authors' threshold marked, the measured heart rate and RR variation, the
hints, and the leads whose hiding lowered the selected finding most. The
occlusion values are laid over the 12-lead chart: each one-second segment of
a lead is tinted where that lead is drawn (one violet hue; the strength
follows the drop, so small effects stay pale), and the detected R peaks are
marked above the rhythm strip. Nurses see the analyses but cannot request,
release or discard them.

## API (internal)

| Endpoint | Purpose |
| -------- | ------- |
| `POST /v1/analyses` `{patient_id, ecg_id, explain}` | Probabilities, thresholds and positive findings for one ECG, with model name, version (SHA-256 prefix of the ONNX file), citation and license; `rhythm` (heart rate, RR variation, R-peak times, RR intervals), `hints`, and with `explain` (default true) `evidence` per finding (drop per lead in the order I, II, III, aVR, aVL, aVF, V1-V6, and per lead and second). 404 for another patient's ECG, 422 for an unreadable ECG, 503 without model files |
| `POST /v1/reports` `{patient_id, ecg_id, requested_by}` | The same analysis (with occlusion), stored as above; returns the analysis plus the ids of report, Observations and Provenance (201). `requested_by` must be a `Practitioner` |
| `GET /health` | FHIR reachable (else 503) and model status (`ready` or `unavailable` with the reason) |
| `GET /v1/validation` | The external validation (`eval/results/summary.json`, bundled into the image; see [EVALUATION.md](EVALUATION.md)); 404 if missing |

On a laptop CPU one analysis takes about 0.13 s without and about 2 s with
the occlusion analysis (133 model runs); the response is about 10 KB. The
container needs about 190 MB of memory.

## Development

```bash
uv sync
uv run pytest            # fake model, no download needed
uv run ruff check . && uv run ruff format --check .
```

`K1_PROVIDER=fake` runs the service without model files (as CI does); the
fake follows a simple rule on the signal and says nothing about medicine.
