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

Requirements: Docker with Docker Compose v2 (about 4 GB RAM free for containers).

```bash
cp .env.example .env    # then set your own POSTGRES_PASSWORD
docker compose up -d --build
docker compose ps       # wait until "fhir" shows (healthy); first start takes a few minutes
```

| Service | URL |
| ------- | --- |
| FHIR API (R4) | http://localhost:8080/fhir |
| Capability statement | http://localhost:8080/fhir/metadata |
| HAPI web tester | http://localhost:8080 |
| Swagger UI | http://localhost:8080/fhir/swagger-ui/index.html |

The FHIR server is bound to `127.0.0.1` only, because it has no authentication
yet. PostgreSQL is not exposed to the host at all: every component talks to the
FHIR API. Data persists in the Docker volume `medai_pgdata`; `docker compose down -v`
deletes it.

### Load synthetic patients

```bash
docker compose run --rm synthea        # generate 500 patients (~1 min)
docker compose run --rm fhir-import    # load them into the FHIR server (~15 min)
```

- Generation is reproducible: the same `SYNTHEA_SEED` and `SYNTHEA_REFERENCE_DATE`
  always produce the same patients. Change them in `.env`; use
  `SYNTHEA_POPULATION=10` for a quick test.
- The import is idempotent: entries are written with `PUT <Type>/<id>`, so
  running it again updates instead of duplicating.
- Generated bundles live in the Docker volume `medai_synthea_output`, not in
  the repository. Billing resources (`Claim`, `ExplanationOfBenefit`) are
  excluded; see [data/synthea/synthea.properties](data/synthea/synthea.properties).

## Data and licenses

| Dataset | Source | License |
| ------- | ------ | ------- |
| Synthetic patients | [Synthea](https://github.com/synthetichealth/synthea) | Apache License 2.0 |

## Roadmap

The full plan with goals, steps, data sources and quality criteria for every
module is in [docs/ROADMAP.md](docs/ROADMAP.md).

- [ ] **F1** Patient record: FHIR server, ~500 synthetic patients, search and record view
- [ ] **F3** Synthetic data generator (Synthea import)
- [ ] **F2** Imaging archive
- [ ] **R1** Brain tumor segmentation
- [ ] **P1** Report explainer for patients
- [ ] **A6** Guideline assistant
- [ ] **K1** ECG analysis
- [ ] **K2** Sepsis early warning
