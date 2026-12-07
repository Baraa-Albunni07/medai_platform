# MedAI Platform

## Vision
Offene Klinik-Plattform als Portfolio-Projekt (GitHub, LinkedIn, Demos für Ärzte).
Ein Kern aus Patientenakte und Bildarchiv; daran docken nacheinander KI-Module
für Fachbereiche an (Radiologie, Neurologie, Kardiologie, Onkologie,
Patientenkommunikation, Klinikalltag, Forschung). Jedes Modul ist ein eigenes
Teilprojekt, alle teilen dieselben Patientendaten.

## Architekturregeln
- Datenstandard: FHIR R4 für alle klinischen Daten, DICOM für Bilder.
- Module lesen und schreiben NUR über die FHIR-API, nie direkt in die Datenbank.
- KI-Ergebnisse werden als FHIR-Ressourcen zurückgeschrieben
  (DiagnosticReport, Observation, RiskAssessment).
- Jedes Modul läuft eigenständig per Docker und im Verbund.
- Lokale Modelle (z. B. MedGemma) für patientennahe Verarbeitung,
  Claude Sonnet über API für Agenten, Planung, Mehrsprachigkeit.
- Jede KI-Ausgabe zeigt, worauf sie sich stützt; der Arzt entscheidet.

## Daten und Recht
- NUR synthetische (Synthea) oder öffentliche Daten. Keine echten Patientendaten.
- Lizenz jedes Datensatzes im README nennen.
- Alles ist ein Forschungsprototyp, kein Medizinprodukt (MDR), nicht für Diagnosen.
- Secrets und API-Keys nur in .env (in .gitignore), nie committen.

## Tech-Stack
- FHIR-Server: HAPI FHIR + PostgreSQL (Docker)
- Backend: Python 3.11+, FastAPI
- Frontend: Next.js (TypeScript), Tailwind
- Bilder (später): Orthanc + OHIF-Viewer
- Auth (später): Keycloak, SMART on FHIR
- Orchestrierung: docker compose

## Ordnerstruktur (Ziel)
```
medai_platform/
  CLAUDE.md
  README.md
  docker-compose.yml
  .env.example
  infra/          # FHIR-Server, DB, Konfiguration
  data/synthea/   # Generator-Konfig und Skripte (generierte Daten nicht committen)
  backend/        # FastAPI
  frontend/       # Next.js
  modules/        # spätere KI-Module, je ein Unterordner
  docs/           # Architektur, Screenshots
```

## Aktuelles Projekt: F1 Patientenakte (+ F3 Datengenerator)
Ziel: Lokaler FHIR-Server mit ca. 500 synthetischen Patienten und eine
Web-Oberfläche zum Suchen von Patienten und Ansehen ihrer Akte
(Stammdaten, Diagnosen, Laborwerte mit Verlaufskurven, Medikation).

Schritte:
1. [x] Repo-Struktur, .gitignore, .env.example, README-Gerüst
2. [x] docker compose: HAPI FHIR + PostgreSQL, Healthcheck
3. [x] Synthea: 500 Patienten erzeugen, Import-Skript in den FHIR-Server
4. [x] FastAPI: /patients (Suche, Paging), /patients/{id},
       /patients/{id}/labs, /patients/{id}/conditions, /patients/{id}/medications
5. [x] Frontend: Suchseite + Patientenseite mit Laborkurven
6. [x] Tests (pytest), GitHub Actions CI, README mit Screenshots

## Roadmap danach
F2 Bildarchiv → R1 Hirntumor-Segmentierung → P1 Befund-Erklärer →
A6 Leitlinien-Assistent → K1 EKG → K2 Sepsis-Frühwarnung → weitere Module.
Ausführlicher Plan (Englisch, für GitHub): docs/ROADMAP.md. Status dort mitpflegen.

## Arbeitsweise
- Sprache mit mir: Deutsch. Code, Kommentare, Commits: Englisch.
- Kleine Schritte; vor größeren Änderungen kurz den Plan nennen.
- Nach jedem Schritt: Checkbox oben aktualisieren.
- Ich bin Student und will lernen: wichtige Entscheidungen kurz erklären.
