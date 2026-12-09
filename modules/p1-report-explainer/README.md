# P1 Report explainer

Module of the MedAI platform that explains laboratory reports to patients in
plain language (roadmap P1, complete; evaluation in
[EVALUATION.md](EVALUATION.md)). The module reads a report through FHIR, writes a checked explanation,
every sentence linked to the values it is about, and stores it back in FHIR as
a preliminary document with provenance. In the platform, doctors create,
check, release or discard explanations in the record's *Befunde* tab and print
released ones for the patient.

> Research prototype with synthetic data. Not a medical device, not for
> diagnosis or treatment. Every explanation is a draft until a doctor
> releases it.

## How it works

```
backend ──POST /v1/explanations──> p1-explainer ──FHIR read──> DiagnosticReport, Observations, Patient
                                         │
              1. facts by code ──────────┤  values, units, reference range, flag (low/normal/high)
              2. model phrases ──────────┤  JSON sentences, each citing fact ids (F1, F2, ...)
              3. checks ─────────────────┤  sources, numbers, flags, no diagnosis, no advice
              4. code adds ──────────────┘  opening sentence + "talk to your doctor" sentence
```

**Facts from code, words from the model.** The model never decides whether a
value is normal. [app/facts.py](app/facts.py) computes the flag from a
reference table with its source ([app/data/reference_ranges.json](app/data/reference_ranges.json):
adult ranges chosen within those listed by Wikipedia's *Reference ranges for
blood tests*, fixed revision, CC BY-SA; sex-specific where needed; lipid
limits are common targets). Values without a range, or in a different unit,
get no flag, and the model must not judge them.

**Every sentence is checked** ([app/validate.py](app/validate.py)):

| Rule | Example that is rejected |
| ---- | ------------------------ |
| cites at least one fact, only facts of this report | a sentence without `sources` |
| every number is a value or range limit of a cited fact | "Ihr Blutzucker liegt bei 95 mg/dL" (it is 73,14) |
| "normal" / "erhöht" / "erniedrigt" / "außerhalb" match the computed flag | "Der RDW-Wert liegt im Referenzbereich" (no range) |
| no diagnosis, disease or cause | "Das deutet auf eine Nierenerkrankung hin" |
| no advice on medication, treatment or diet | "Vermeiden Sie kaliumreiche Lebensmittel" |

If anything fails, the model gets one more attempt with the list of problems.
Sentences that still fail are removed and reported in `removed`; the whole
explanation is rejected (HTTP 422) if a value outside its range would go
unexplained. The opening sentence and the closing *"Bitte besprechen Sie
diesen Befund mit Ihrer Ärztin oder Ihrem Arzt …"* come from code, so they are
always there.

**Languages: German, English, Turkish, Arabic, Ukrainian.** The explanation
is always written and checked in German first. For another language the model
translates the checked sentences one by one as plain text (a 4B model handles
one short sentence far better than a JSON document: asked for JSON, it
returned German instead of Arabic), and every translation is checked again
([app/translate.py](app/translate.py), word lists per language in
[app/languages.py](app/languages.py)):

- no new numbers, and the patient's measured value must still be there (a
  range limit may be dropped: less information, not wrong information);
- the words for within / above / below must match the computed flags
  ("the normal range" and limits such as "under 200" or "вище 50" describe
  the range and are not read as a judgement);
- no advice or diagnosis words; digits 0-9 only; the target script; not left
  in German.

A failing sentence gets one more attempt; then it is left out, and the
translation is rejected if a value outside its range would go unexplained.
Opening and closing sentences and the handout's headings are fixed texts per
language, written by the developer (not certified translations). The record
shows every translated sentence with its checked German original, and states
that only someone who reads the language can judge the wording: the checks
catch wrong numbers and wrong flags, **not** a wrong word for a substance
(seen in testing: Arabic "urea in urine" for urea in blood, "creatine" for
creatinine).

**Stored in FHIR** ([app/writeback.py](app/writeback.py)), in one transaction:

| Resource | Content |
| -------- | ------- |
| `DocumentReference` | category `urn:medai:document-category\|patient-explanation`, `docStatus` **preliminary**, `context.related` → the report; attachments: plain text, and the sentences with facts and sources (`application/vnd.medai.p1-explanation+json`) |
| `Device` | the model (`medgemma:4b`) with its exact build (Ollama digest), author of the document |
| `Provenance` | model as author, requesting doctor as enterer; the report, every result and the reference table as sources |

Releasing (`docStatus` final, the doctor as `authenticator`) and discarding
(`entered-in-error`) are done by the platform backend, doctors only, each with
another `Provenance` (the doctor as verifier).

Example (MedGemma 4B, synthetic patient, basic metabolic panel):

> Hier ist eine Erklärung Ihres Laborbefunds „Elektrolyte, Niere, Blutzucker“ vom 22.08.2026 in einfacher Sprache.
> Ihr Blutzucker liegt mit 73,14 mg/dL im Referenzbereich von 70 bis 100 mg/dL. *[F1]*
> … *(six more values in range)*
> Ihr Bikarbonat liegt mit 21,27 mmol/L unterhalb des Referenzbereichs von 23 bis 30 mmol/L. *[F8]*
> Bitte besprechen Sie diesen Befund mit Ihrer Ärztin oder Ihrem Arzt. Nur sie können die Werte im Zusammenhang mit Ihrer Gesundheit beurteilen.

Known limits of the 4B model so far: a monotonous style, little explanation of
what a value means, and occasional grammar mistakes ("Ihr Rote
Blutkörperchen"); the checks catch wrong statements, not style. The
[evaluation](EVALUATION.md) measures this on 30 synthetic reports.

- **Only FHIR:** the module reads the report and its results through the FHIR
  API; it has no database and no access to other components.
- **Swappable model** ([app/llm.py](app/llm.py)): `OllamaModel` (MedGemma,
  local, nothing leaves the machine) or `FakeModel` (deterministic, for tests
  and CI without a GPU). Chosen with `P1_PROVIDER=ollama|fake`.
- **Reproducible:** temperature 0 and a fixed seed; the model's exact build
  (Ollama digest) is reported with every draft.
- **Internal API:** reachable only inside the Docker network; the platform
  backend checks who may ask.

## Run

```bash
docker compose --profile ai up -d                  # Ollama on the NVIDIA GPU + the module
docker compose --profile ai run --rm ollama-pull   # once: download medgemma:4b (~3.3 GB)
```

Without a GPU, set `P1_PROVIDER=fake` in `.env`.

On a laptop RTX 5070 (8 GB) MedGemma 4B runs fully on the GPU: a draft for an
8-value panel takes 3-12 seconds once the model is loaded (~34 tokens/s), a
retry about twice that.
The first request after a start loads the model into the GPU and takes 1-2
minutes; Ollama keeps it loaded for 30 minutes. The Docker VM needs about
3 GB of free memory for loading; with the whole platform running on a 16 GB
machine that is tight.

## Model and terms

[MedGemma](https://developers.google.com/health-ai-developer-foundations/medgemma)
4B by Google, served by Ollama (`medgemma:4b`). HAI-DEF is provided under and
subject to the [Health AI Developer Foundations Terms of Use](https://developers.google.com/health-ai-developer-foundations/terms).
This project does not redistribute the model; each user downloads it. Offering
the module as a public web service counts as distribution under those terms
and needs the notices and checks they require.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```
