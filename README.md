# MedAI Platform

An open clinical platform prototype: a core of **electronic patient record** and
**imaging archive**, with AI modules for individual specialties (radiology,
neurology, cardiology, oncology, patient communication, clinical workflow,
research) docking onto shared patient data via **FHIR R4**.

> **Disclaimer:** This is a research and portfolio prototype. It is **not a
> medical device** (EU MDR) and must not be used for diagnosis or treatment.
> It contains **only synthetic or public data**, never real patient data.

## Architecture

- **Clinical data:** FHIR R4 (HAPI FHIR server on PostgreSQL)
- **Images (planned):** DICOM via Orthanc + OHIF viewer
- **Modules** read and write exclusively through the FHIR API. AI results are
  written back as FHIR resources (`DiagnosticReport`, `Observation`,
  `RiskAssessment`) and always show their evidence. The clinician decides.

## Tech stack

| Layer          | Technology                       |
| -------------- | -------------------------------- |
| FHIR server    | HAPI FHIR + PostgreSQL (Docker)  |
| Backend        | Python 3.11+, FastAPI            |
| Frontend       | Next.js (TypeScript), Tailwind   |
| Orchestration  | docker compose                   |
| Imaging (later)| Orthanc, OHIF                    |
| Auth (later)   | Keycloak, SMART on FHIR          |

## Repository layout

```
infra/          FHIR server, database, configuration
data/synthea/   Synthea config and scripts (generated data is not committed)
backend/        FastAPI service
frontend/       Next.js web app
modules/        AI modules, one subfolder each
docs/           Architecture notes, screenshots
```

## Quickstart

_Coming soon._

```bash
cp .env.example .env   # then set your own values
docker compose up -d
```

## Data and licenses

| Dataset | Source | License |
| ------- | ------ | ------- |
| Synthetic patients | [Synthea](https://github.com/synthetichealth/synthea) | Apache License 2.0 |

## Roadmap

- [ ] **F1** Patient record: FHIR server, ~500 synthetic patients, search and record view
- [ ] **F3** Synthetic data generator (Synthea import)
- [ ] **F2** Imaging archive
- [ ] **R1** Brain tumor segmentation
- [ ] **P1** Report explainer for patients
- [ ] **A6** Guideline assistant
- [ ] **K1** ECG analysis
- [ ] **K2** Sepsis early warning
