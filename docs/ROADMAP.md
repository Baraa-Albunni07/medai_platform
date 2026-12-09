# MedAI Platform: Project Plan

This document is the full plan for the platform: what gets built, in which
order, and the rules every part follows. Status is tracked here and in
[CLAUDE.md](../CLAUDE.md).

> Research and portfolio prototype. Not a medical device (EU MDR), not for
> diagnosis or treatment. Only synthetic or public data, never real patients.

**Status legend:** ✅ done · 🔄 in progress · ⏳ planned · 💡 candidate (not yet decided)

---

## 1. Vision

An open clinical platform that shows how AI can support clinicians *inside* a
standards-based hospital IT landscape, not as isolated demos.

- **One core:** a patient record (FHIR) and an imaging archive (DICOM).
- **Many modules:** AI features for individual specialties dock onto the core
  one after another. Each module is its own sub-project, but all of them share
  the same patients.
- **Audience:** GitHub and LinkedIn portfolio, live demos for clinicians.

## 2. Architecture

```mermaid
flowchart LR
    subgraph Core
        FHIR[(HAPI FHIR R4<br/>+ PostgreSQL)]
        PACS[(Orthanc<br/>DICOM)]
    end
    Synthea[Synthea<br/>synthetic patients] -->|FHIR bundles| FHIR
    Backend[FastAPI backend] <-->|FHIR REST| FHIR
    Frontend[Next.js frontend] <--> Backend
    Viewer[OHIF viewer] <--> PACS
    subgraph Modules
        M1[AI module A]
        M2[AI module B]
    end
    M1 <-->|FHIR REST| FHIR
    M2 <-->|FHIR REST / DICOMweb| FHIR
    M2 <--> PACS
```

### Rules every component follows

| Rule | Why |
| ---- | --- |
| FHIR R4 for all clinical data, DICOM for images | Interoperable with real hospital systems; skills transfer. |
| Modules read and write **only through the FHIR API**, never the database | Modules stay replaceable; the database is not exposed to the host at all. |
| AI results are written back as FHIR resources (`DiagnosticReport`, `Observation`, `RiskAssessment`) | Results appear in the patient record like any other finding. |
| Every AI output shows its evidence (source data, model, version) | Traceability; the clinician decides, the AI suggests. Recorded via `Provenance`. |
| Every module runs standalone via Docker and as part of the whole platform | Each module can be demoed and developed on its own. |
| Local models (e.g. MedGemma) for patient-level data, Claude Sonnet via API for agents, planning, multilingual text | Patient data stays local by default. |
| Secrets only in `.env`, never committed | Basic security hygiene from day one. |

### Tech stack

| Layer | Technology | Phase |
| ----- | ---------- | ----- |
| FHIR server | HAPI FHIR 8.12 + PostgreSQL 17 | F1 |
| Synthetic data | Synthea 4.0 | F3 |
| Backend | Python 3.11+, FastAPI | F1 |
| Frontend | Next.js (TypeScript), Tailwind | F1 |
| Imaging | Orthanc (DICOM/DICOMweb), OHIF viewer | F2 |
| Auth | Keycloak, SMART on FHIR | X1 |
| ML | PyTorch, MONAI | R1+ |
| LLM | MedGemma (local), Claude Sonnet (API) | P1+ |
| Orchestration | docker compose | all |
| CI | GitHub Actions | F1 |

---

## 3. Foundation

### F1 Patient record (+ F3 data generator) ✅

**Goal:** A local FHIR server with about 500 synthetic patients and a web UI to
search patients and view their record: demographics, diagnoses, lab values with
trend charts, medication.

| # | Step | Status |
| - | ---- | ------ |
| 1 | Repository structure, `.gitignore`, `.env.example`, README skeleton | ✅ |
| 2 | docker compose: HAPI FHIR + PostgreSQL with healthchecks | ✅ |
| 3 | Synthea: generate 500 patients, idempotent import into the FHIR server | ✅ |
| 4 | FastAPI: `/patients` (search, paging), `/patients/{id}`, `/patients/{id}/labs`, `/patients/{id}/conditions`, `/patients/{id}/medications` | ✅ |
| 5 | Frontend: patient search page and patient page with lab trend charts | ✅ |
| 6 | Tests (pytest), GitHub Actions CI, README with screenshots | ✅ |

**Done when:** `docker compose up` plus two tool commands give a working patient
record in the browser, CI is green, and the README shows screenshots.

### F4 Clinical documentation (write access) ✅

**Goal:** Use the record like a clinical information system: register patients
and document everything that happens in day-to-day care. Every entry is stored
as a FHIR resource through the FHIR API.

| Area | What can be entered | FHIR resource |
| ---- | ------------------- | ------------- |
| Patient | Name, sex, date of birth, address, phone, language, marital status | `Patient` |
| Visit | Admission (outpatient, inpatient, emergency), reason, discharge | `Encounter` |
| Vital signs | Blood pressure, heart and respiratory rate, temperature, SpO₂, weight, height, pain; BMI computed | `Observation` |
| Lab results | Manual entry from the lab catalog | `Observation` |
| Diagnoses | SNOMED CT code or free text; resolve, mark as entered in error | `Condition` |
| Allergies | Substance, category, criticality, reaction | `AllergyIntolerance` |
| Prescriptions | Drug, dosage, indication; stop | `MedicationRequest` |
| Treatment plan | Title, goal, activities, period, status | `CarePlan` |
| Notes | Progress notes, reports | `DocumentReference` |

Rules: nothing is deleted (errors are marked `entered-in-error` and stay in the
history, as clinical records must remain traceable); every entry records who and
when (the logged-in user since X1; before that the demo user "Dr. Demo"); codes come from a catalog
built from the Synthea data, with free text as fallback.

| # | Step | Status |
| - | ---- | ------ |
| 1 | Backend: recorder, code catalogs, write endpoints, status changes, tests | ✅ |
| 2 | Frontend: new patient, edit demographics, "Document" menu with forms, status actions, treatment plan and notes views | ✅ |
| 3 | CI end-to-end test writes data; README and screenshots | ✅ |

### F2 Imaging archive ✅

**Goal:** Store and view medical images next to the patient record.

- Orthanc as DICOM server (DICOMweb enabled), OHIF viewer in the browser.
- Load public DICOM studies and link them to Synthea patients via FHIR
  `ImagingStudy`, so the patient page shows "imaging" with a viewer link.
- **Data:** public collections from The Cancer Imaging Archive (TCIA). Licenses
  differ per collection and are listed in the README.

| # | Step | Status |
| - | ---- | ------ |
| 1 | Orthanc (DICOM server, DICOMweb) in docker compose, login from `.env` | ✅ |
| 2 | OHIF viewer behind a read-only DICOMweb proxy that adds the login | ✅ |
| 3 | Import two glioblastoma MRI examinations (UPENN-GBM, CC BY 4.0) into Orthanc and FHIR `ImagingStudy` (labelled demo assignment) | ✅ |
| 4 | Backend: `/patients/{id}/imaging`, archived vs. metadata-only studies | ✅ |
| 5 | Frontend: *Bildarchiv* page and *Bildgebung* tab with links into the viewer | ✅ |
| 6 | Tests, CI, README with licenses and screenshots | ✅ |

### X1 Authentication (cross-cutting) ✅

**Goal:** Log in like in a real clinic, with roles.

- Keycloak as identity provider, SMART on FHIR app launch.
- Roles: clinician, patient (for P1), researcher (read-only, pseudonymized).
- Introduced before any module that is demoed outside localhost.

| # | Step | Status |
| - | ---- | ------ |
| 1 | Keycloak in docker compose: realm `medai`, roles `arzt` and `pflege`, demo users, clients for frontend, API audience and CI | ✅ |
| 2 | Backend: verify tokens (signature, issuer, audience, expiry), role-based write permissions, logged-in user as recorder | ✅ |
| 3 | Frontend: login (Authorization Code + PKCE, server-side session), user and logout in the header, actions per role | ✅ |
| 4 | Tests, CI with Keycloak, README | ✅ |

Later: SMART on FHIR app launch and protection at the FHIR server itself; roles
`patient` (with P1) and `researcher` (with the research modules).

---

## 4. AI modules

Order follows the roadmap: each module builds on what the previous ones added.

### R1 Brain tumor segmentation (Radiology / Neurology) ⏸️ deferred

Deferred in favour of P1; the imaging archive it needs is in place.

- **Input:** brain MRI (T1, T1c, T2, FLAIR) from the imaging archive.
- **Output:** segmentation mask as DICOM SEG in Orthanc, tumor volumes as FHIR
  `Observation`, summary as `DiagnosticReport`. Overlay visible in OHIF.
- **Model:** nnU-Net or a MONAI model trained on the BraTS dataset.
- **Data:** BraTS challenge data. License to be confirmed before use.
- **Evidence shown:** model version, input series, Dice score on the validation set.

### P1 Report explainer (Patient communication) ✅

- **Input:** a laboratory `DiagnosticReport` with its results (Synthea panels:
  electrolytes and kidney, blood count, lipids, ...); imaging reports once R1
  exists.
- **Output:** a plain-language explanation for patients in several languages,
  every sentence linked to the results it explains, stored as a
  `DocumentReference` with `Provenance` (model, version, inputs). Preliminary
  until a doctor releases it.
- **Facts from code, words from the model:** values, units and the flag
  (high / normal / low, from a reference-range table with its source) are
  computed by the module; the model only phrases them. A validator rejects
  sentences without a source, numbers that are not in the report, diagnoses
  and medication advice; the "talk to your doctor" sentence is added by code.
- **Model:** MedGemma 4B locally via Ollama (Health AI Developer Foundations
  terms); the model interface is swappable (a fake model for tests and CI).

| # | Step | Status |
| - | ---- | ------ |
| 1 | Reports in the record: `GET /patients/{id}/reports`, *Befunde* tab | ✅ |
| 2 | Module skeleton `modules/p1-report-explainer` (FastAPI, Docker), Ollama + MedGemma, swappable model | ✅ |
| 3 | Facts and guardrails: reference ranges with source, prompt, JSON output, validator | ✅ |
| 4 | Write-back: `DocumentReference` (preliminary) + `Provenance`; release or discard by doctors only | ✅ |
| 5 | UI: "explain for patient", sentence-to-value highlighting, release/discard, patient printout (language choice moves to step 6) | ✅ |
| 6 | Languages (English, Turkish, Arabic, Ukrainian), evaluation on 30 reports ([EVALUATION.md](../modules/p1-report-explainer/EVALUATION.md)), overview page, tests and CI, README | ✅ |

### A6 Guideline assistant (Clinical workflow) ⏸️ deferred

Deferred in favour of K1.

- **Input:** a clinician's question plus the patient's context from FHIR.
- **Output:** an answer with citations to openly licensed clinical guidelines
  (retrieval-augmented generation). No answer without a source.
- **Model:** Claude Sonnet as agent, local embeddings for retrieval.
- **Data:** only guidelines whose license permits this use; listed in the README.

### K1 ECG analysis (Cardiology) ✅

Started before A6.

- **Input:** 12-lead ECG, stored as FHIR `Observation` with `SampledData`
  (500 Hz, 10 s); the cardiologist's original report as `DiagnosticReport`.
- **Output:** six findings as `Observation`s in a preliminary
  `DiagnosticReport`, with the leads and segments that drove each prediction;
  a doctor releases or discards it.
- **Model:** pretrained network by Ribeiro et al., *Automatic diagnosis of the
  12-lead ECG using a deep neural network*, Nat Commun 11:1760 (2020);
  weights CC BY 4.0 ([Zenodo 3765717](https://zenodo.org/records/3765717)).
  Trained on the Brazilian CODE dataset, never on PTB-XL. Outputs:
  1st-degree AV block, right and left bundle branch block, sinus bradycardia,
  atrial fibrillation, sinus tachycardia. Converted once from Keras to ONNX;
  the service runs ONNX Runtime on the CPU.
- **Facts from code:** heart rate and RR intervals from detected R peaks,
  used to cross-check bradycardia, tachycardia and atrial fibrillation
  (irregular RR); occlusion analysis (hide one lead, or one second of one
  lead, and measure how much the probability changes) shows what drove a
  result.
- **Data:** PTB-XL 1.0.3 (PhysioNet), CC BY 4.0. Recordings are linked to
  Synthea patients of the same sex and similar age as a labelled demo
  assignment. Because the model never saw PTB-XL, all of it serves as an
  **external validation** set.

| # | Step | Status |
| - | ---- | ------ |
| 1 | ECG in the record: PTB-XL selection, `Observation` with `SampledData` (12 leads), original report as `DiagnosticReport`, import, `GET /patients/{id}/ecgs`, *EKG* tab with a 12-lead view | ✅ |
| 2 | Module skeleton `modules/k1-ecg-analysis` (FastAPI, Docker): weights download (MD5), Keras to ONNX, ONNX Runtime, resampling 500 to 400 Hz, fake model for tests; conversion checked against the authors' published predictions | ✅ |
| 3 | Facts and evidence: heart rate and RR variation from R peaks (cross-check of SB/ST/AF), occlusion per lead and per second | ✅ |
| 4 | Write-back: `DiagnosticReport` (preliminary) + `Observation`s (six findings in SNOMED CT, measured heart rate) + `Device` + `Provenance` in one transaction; release or discard by doctors only (backend) | ✅ |
| 5 | UI: "EKG analysieren" in the *EKG* tab, probabilities against thresholds, measured rate and hints, occlusion heatmap on the 12-lead chart with R-peak marks; release or discard for doctors | ✅ |
| 6 | External validation on PTB-XL folds 9 and 10 (4,381 ECGs, [EVALUATION.md](../modules/k1-ecg-analysis/EVALUATION.md)); bradycardia hint moved to below 50/min after it; module page with status, validation and recent analyses; end-to-end test in CI; README | ✅ |

### K2 Sepsis early warning (Intensive care) ⏳

- **Input:** vital signs and lab values over time from FHIR.
- **Output:** a risk score as FHIR `RiskAssessment`, with the contributing
  factors (e.g. lactate, heart rate trend). Shown as a warning on the patient page.
- **Data:** PhysioNet/CinC Challenge 2019 sepsis dataset (license to confirm),
  plus Synthea vital signs for the demo.

### More modules 💡

Candidates for the remaining specialties. Not yet decided or ordered.

| Specialty | Idea |
| --------- | ---- |
| Oncology | Tumor board summary: one page per patient from conditions, imaging, labs and medication. |
| Neurology | Stroke imaging triage on CT. |
| Clinical workflow | Discharge letter draft from the encounter's FHIR data. |
| Research | Cohort finder: natural-language questions turned into FHIR searches over pseudonymized data. |

---

## 5. Quality bar for every module

Each module counts as done only when:

- [ ] It runs standalone (`docker compose` in its folder) and inside the platform.
- [ ] It reads and writes only through FHIR or DICOMweb.
- [ ] Its outputs carry `Provenance` (model, version, inputs) and are visible in the UI.
- [ ] It has tests, and model metrics are documented on a held-out test set.
- [ ] Its README names the data sources with their licenses and the limits of the model.
- [ ] It has a screenshot or short demo GIF.

## 6. Data and licenses

| Dataset | Used in | License |
| ------- | ------- | ------- |
| Synthea synthetic patients | F1, all | Apache 2.0 |
| TCIA collections | F2, R1 | Per collection (mostly CC BY) |
| BraTS | R1 | To confirm |
| PTB-XL 1.0.3 | K1 | CC BY 4.0 |
| Ribeiro et al. 2020 ECG model weights (Zenodo 3765717) | K1 | CC BY 4.0 |
| PhysioNet/CinC 2019 Sepsis | K2 | To confirm |

Licenses are checked before a dataset enters the repository or a demo.
