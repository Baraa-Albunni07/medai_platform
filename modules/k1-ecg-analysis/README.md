# K1 ECG analysis

Module of the MedAI platform that assesses 12-lead ECGs with a pretrained
neural network (roadmap K1, step 2 of 6). It reads an ECG through FHIR and
returns the probabilities of six findings. From step 4 on it stores the
result as a preliminary report that a doctor releases or discards.

> Research prototype with public data. Not a medical device, not for
> diagnosis or treatment.

## Model

**Ribeiro AH, Ribeiro MH, Paixão GMM, et al. Automatic diagnosis of the
12-lead ECG using a deep neural network. Nat Commun 11, 1760 (2020).**
[doi:10.1038/s41467-020-15432-4](https://doi.org/10.1038/s41467-020-15432-4)

- A residual network (6.4 million parameters), trained on over two million
  ECGs of the CODE study (Telehealth Network of Minas Gerais, Brazil).
  It never saw PTB-XL, so PTB-XL can serve as external validation (step 6).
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

## API (internal)

| Endpoint | Purpose |
| -------- | ------- |
| `POST /v1/analyses` `{patient_id, ecg_id}` | Probabilities, thresholds and positive findings for one ECG, with model name, version (SHA-256 prefix of the ONNX file), citation and license; 404 for another patient's ECG, 422 for an unreadable ECG, 503 without model files |
| `GET /health` | FHIR reachable (else 503) and model status (`ready` or `unavailable` with the reason) |

On a laptop CPU one analysis takes about 0.13 s; the container needs about
190 MB of memory.

## Development

```bash
uv sync
uv run pytest            # fake model, no download needed
uv run ruff check . && uv run ruff format --check .
```

`K1_PROVIDER=fake` runs the service without model files (as CI does); the
fake follows a simple rule on the signal and says nothing about medicine.
