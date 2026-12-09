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

## Abgeschlossen: K1 EKG-Analyse (A6 zurückgestellt)
Ziel: 12-Kanal-EKGs in der Akte anzeigen und von einem vortrainierten Modell
einordnen lassen; die Akte zeigt, welche Ableitungen und Abschnitte
entscheidend waren. Ergebnis vorläufig, bis ein Arzt es freigibt.
Daten: PTB-XL 1.0.3 (PhysioNet, CC BY 4.0), EKGs als gekennzeichnete
Demo-Zuordnung zu Synthea-Patienten. Modell: Ribeiro et al. 2020
(Nat Commun 11:1760), Gewichte CC BY 4.0 (Zenodo 3765717), trainiert auf
CODE (Brasilien), nie auf PTB-XL: 1dAVb, RBBB, LBBB, SB, AF, ST.

Schritte:
1. [x] EKG in der Akte: PTB-XL-Auswahl, Observation mit SampledData
       (12 Ableitungen), Originalbefund als DiagnosticReport, Import,
       /patients/{id}/ecgs, Reiter "EKG" mit 12-Kanal-Ansicht
2. [x] Modul-Gerüst: modules/k1-ecg-analysis (FastAPI, Docker), Gewichte
       laden (MD5), Keras → ONNX, ONNX Runtime (CPU), Vorverarbeitung
       500 → 400 Hz, Fake-Modell für Tests
3. [x] Fakten aus Code und Begründung: Herzfrequenz aus R-Zacken
       (Gegenprüfung SB/ST), Occlusion je Ableitung und Abschnitt
4. [x] Zurückschreiben: DiagnosticReport (vorläufig) + Observations +
       Device + Provenance; Freigeben/Verwerfen nur durch Arzt
5. [x] Oberfläche: "EKG analysieren", Wahrscheinlichkeiten, Heatmap
6. [x] Externe Validierung auf PTB-XL (4.381 EKGs, EVALUATION.md),
       Brady-Hinweis auf unter 50/min, K1-Seite, E2E-Test, README

## Abgeschlossen: P1 Befund-Erklärer (R1 zurückgestellt)
Ziel: Laborbefunde für Patienten verständlich erklären, in mehreren Sprachen.
Jeder Satz verweist auf die Werte, auf die er sich stützt; Zahlen und
Bewertungen (hoch/normal/niedrig) berechnet der Code, das Modell formuliert nur.
Die Erklärung ist vorläufig, bis eine Ärztin sie freigibt.
Modell: MedGemma lokal über Ollama (Nutzungsbedingungen: Health AI Developer
Foundations; keine öffentliche Demo ohne Prüfung).

Schritte:
1. [x] Befunde in der Akte: /patients/{id}/reports, Reiter "Befunde"
2. [x] Modul-Gerüst: modules/p1-report-explainer (FastAPI, Docker), Ollama +
       MedGemma, austauschbares Modell (Fake für Tests)
3. [x] Fakten und Leitplanken: Referenzbereiche mit Quelle, Prompt, JSON-Antwort,
       Prüfregeln (Quellen, Zahlen, keine Diagnosen/Medikamente)
4. [x] Zurückschreiben: DocumentReference (vorläufig) + Provenance;
       Freigeben/Verwerfen nur durch Arzt
5. [x] Oberfläche: "Für Patienten erklären", Satz ↔ Wert markieren,
       Sprachwahl, Patientenausdruck
6. [x] Weitere Sprachen, Evaluation (30 Befunde), Tests/CI, README
   - [x] 6a Sprachen: Englisch, Türkisch, Arabisch (RTL), Ukrainisch; Übersetzung Satz für Satz, erneut geprüft
   - [x] 6b Evaluation (modules/p1-report-explainer/EVALUATION.md), Übersichtsseite, abschließende Doku

## Abgeschlossen: Demo-Qualität
Ziel: Die Plattform so abrunden, dass sie Ärzten gezeigt werden kann.

Schritte:
1. [x] Bessere Suche: Name, Geburtsdatum (TT.MM.JJJJ) oder Patientennummer
2. [x] Startseite / Arbeitsplatz: Kennzahlen, offene Besuche, zuletzt
       geöffnete Patienten, neue Bilder, Schnellaktionen
3. [x] Druckansicht / PDF: Übersicht mit Medikationsplan
4. [x] Tablet-tauglich: einklappbare Seitenleiste, getestet im iPad-Format
5. [x] Anmeldung (X1): Keycloak, Demo-Benutzer mit Rollen, Benutzer als Erfasser
   - [x] 5a Keycloak im docker compose (Realm, Rollen arzt/pflege, Demo-Benutzer)
   - [x] 5b Backend prüft Token und Rolle, Benutzer als Erfasser
   - [x] 5c Frontend: Anmeldung, Name/Rolle/Abmelden, Knöpfe je Rolle
   - [x] 5d Tests, CI mit Keycloak, README

## Abgeschlossen: F2 Bildarchiv
Ziel: Medizinische Bilder (DICOM) speichern und im Browser ansehen, verknüpft
mit der Patientenakte. Grundlage für R1 (Hirntumor-Segmentierung).
Bilder in Orthanc (DICOMweb), Anzeige im OHIF-Viewer, Verknüpfung über
FHIR `ImagingStudy`. Nur öffentliche Bilddaten (TCIA) mit Lizenz im README;
die Zuordnung zu Synthea-Patienten ist eine gekennzeichnete Demo-Verknüpfung.

Schritte:
1. [x] Orthanc (DICOM-Server, DICOMweb) in docker compose, Zugangsdaten in .env
2. [x] OHIF-Viewer mit Proxy zu Orthanc
3. [x] Import: öffentliche MRT-Serien (TCIA) nach Orthanc + FHIR ImagingStudy
4. [x] Backend: /patients/{id}/imaging
5. [x] Frontend: Seite "Bildarchiv" und Tab "Bildgebung" mit Link in den Viewer
6. [x] Tests, CI, README mit Lizenzen und Screenshots

## Abgeschlossen: F4 Dokumentation (Schreibzugriff wie im KIS)
Patienten anlegen, Stammdaten bearbeiten, alles dokumentieren (Besuch,
Vitalwerte, Labor, Diagnose, Allergie, Verordnung, Behandlungsplan, Notiz).
Nichts wird gelöscht: Fehler werden als `entered-in-error` markiert.
Erfasser bis zur Anmeldung (X1): fester Demo-Benutzer "Dr. Demo" (Practitioner).
Codes: SNOMED/RxNorm/LOINC-Katalog aus den Synthea-Daten, plus Freitext.

Schritte:
1. [x] Backend: Erfasser, Kataloge, Schreib-Endpunkte (Patient, Encounter,
       Vitalwerte, Labor, Diagnose, Allergie, Verordnung, CarePlan, Notiz),
       Statusänderungen, Tests
2. [x] Frontend: Neuer Patient, Stammdaten bearbeiten, Menü "Dokumentieren"
       mit Formularen, Status-Aktionen, Tabs Behandlungsplan und Notizen
3. [x] CI-E2E schreibt Daten, README, Screenshots

## Abgeschlossen: F1 Patientenakte (+ F3 Datengenerator)
Lokaler FHIR-Server mit 500 synthetischen Patienten, KIS-Oberfläche auf Deutsch
(Patientenliste, Akte mit Übersicht, Vitalwerte, Labor, Diagnosen, Medikation, Verlauf).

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
