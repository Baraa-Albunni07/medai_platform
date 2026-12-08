"""Language models behind one small interface.

OllamaModel talks to a local Ollama server (MedGemma by default), so no
patient data leaves the machine. FakeModel is a deterministic stand-in for
tests and CI, which have no GPU. Both answer with text; with a JSON schema,
Ollama constrains the answer to that schema (structured output).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

import httpx


class ModelUnavailableError(Exception):
    """The model server is down or the model is not installed."""


@dataclass(frozen=True)
class ModelInfo:
    name: str
    #: Exact build of the weights (Ollama digest), recorded with every result
    version: str


class Model(Protocol):
    async def info(self) -> ModelInfo: ...

    async def generate(self, system: str, prompt: str, schema: dict | None = None) -> str: ...


class OllamaModel:
    def __init__(self, base_url: str, model: str, http: httpx.AsyncClient, timeout_s: float):
        self._base = base_url
        self._model = model
        self._http = http
        self._timeout = timeout_s

    async def info(self) -> ModelInfo:
        try:
            response = await self._http.get(f"{self._base}/api/tags", timeout=5)
            response.raise_for_status()
        except httpx.HTTPError as err:
            raise ModelUnavailableError(f"Ollama unreachable at {self._base}: {err}") from err
        for entry in response.json().get("models", []):
            if entry.get("name") == self._model or entry.get("model") == self._model:
                return ModelInfo(name=self._model, version=str(entry.get("digest", ""))[:12])
        raise ModelUnavailableError(
            f"Model {self._model} is not installed "
            "(docker compose --profile ai run --rm ollama-pull)"
        )

    async def generate(self, system: str, prompt: str, schema: dict | None = None) -> str:
        body: dict = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            # Temperature 0 and a fixed seed: the same report gives the same
            # wording, which makes results reviewable and the evaluation repeatable.
            "options": {"temperature": 0, "seed": 42},
        }
        if schema is not None:
            body["format"] = schema
        try:
            response = await self._http.post(
                f"{self._base}/api/chat", json=body, timeout=self._timeout
            )
            response.raise_for_status()
        except httpx.HTTPError as err:
            raise ModelUnavailableError(f"Ollama request failed: {err}") from err
        return response.json()["message"]["content"]


class FakeModel:
    """Answers deterministically from the prompt; no model, no GPU.

    With a schema it returns the canned JSON given at construction (tests
    choose it) or, without one, one correct sentence per fact read from the
    prompt's fact lines, so the whole pipeline runs in CI. Without a schema it
    returns a fixed sentence.
    """

    def __init__(self, canned: dict | None = None):
        self.canned = canned
        self.calls: list[tuple[str, str, dict | None]] = []

    async def info(self) -> ModelInfo:
        return ModelInfo(name="fake", version="0")

    async def generate(self, system: str, prompt: str, schema: dict | None = None) -> str:
        self.calls.append((system, prompt, schema))
        if schema is not None:
            return json.dumps(self.canned if self.canned is not None else _sentences_from(prompt))
        return "Dies ist eine Test-Erklärung ohne Sprachmodell."


def _sentences_from(prompt: str) -> dict:
    """One sentence per fact line ("F1: Name | Wert ... | Bewertung: ...")."""
    sentences = []
    for line in prompt.splitlines():
        head, _, rest = line.partition(":")
        if not (head.startswith("F") and head[1:].isdigit() and "Bewertung:" in rest):
            continue
        name = rest.split("|")[0].strip()
        rating = rest.split("Bewertung:")[1].split("|")[0].strip()
        text = (
            f"Für {name} gibt es hier keine Bewertung."
            if rating.startswith("keine Bewertung")
            else f"{name} liegt {rating}."
        )
        sentences.append({"text": text, "sources": [head]})
    return {"sentences": sentences}
