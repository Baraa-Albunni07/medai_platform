# P1 Report explainer

Module of the MedAI platform that explains laboratory reports to patients in
plain language. Work in progress (roadmap P1, step 2 of 6): the module reads a
report through FHIR and asks the language model for a first draft. Guardrails,
the stored result (`DocumentReference` + `Provenance`) and the UI follow.

> Research prototype with synthetic data. Not a medical device, not for
> diagnosis or treatment. Every explanation is a draft until a doctor
> releases it.

## How it works

```
backend ──POST /v1/drafts──> p1-explainer ──FHIR read──> DiagnosticReport + Observations
                                   │
                                   └──> language model (Ollama, local GPU)
```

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
8-value panel takes about 2 seconds once the model is loaded (~34 tokens/s).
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
