"""Download the pretrained ECG model of Ribeiro et al. (2020) and convert it to ONNX.

    python convert.py <output dir>

Model: A.H. Ribeiro et al., "Automatic diagnosis of the 12-lead ECG using a
deep neural network", Nat Commun 11, 1760 (2020). Weights:
doi:10.5281/zenodo.3765717, CC BY 4.0. Changes made here: format conversion
from Keras HDF5 to ONNX only; weights and architecture are unchanged.

Steps:
  1. Download model.zip from Zenodo (cached in the output dir) and check its MD5.
  2. Load model/model.hdf5 (the model of the paper) with Keras.
  3. Convert to ONNX (opset 17) with tf2onnx.
  4. Check: Keras and ONNX give the same probabilities on random input and
     on a synthetic test signal (maximum absolute difference below 1e-4).
  5. Check against the authors: run the ONNX model on their test set (CODE
     test, 827 ECGs, doi:10.5281/zenodo.3765780) exactly as their predict.py
     does, and compare with the probabilities they published
     (dnn_predicts/model.npy). This proves the conversion and the input
     format: 400 Hz, 4096 samples zero-padded on both sides, values in mV,
     leads in the order I, II, III, aVL, aVF, aVR, V1-V6. (The repository
     README lists aVR, aVL, aVF; the test-set README and the Einthoven /
     Goldberger relations between the channels show aVL, aVF, aVR.)
  6. Write ribeiro2020.onnx and model.json (source, license, checksums,
     labels, thresholds, input format, tool versions, measured differences).
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import h5py
import numpy as np
import onnxruntime as ort
import tensorflow as tf
import tf2onnx

ZIP_URL = "https://zenodo.org/api/records/3765717/files/model.zip/content"
ZIP_MD5 = "82cdf807d3ed9dbdf664a66466fb4589"
MEMBER = "model/model.hdf5"
LABELS = ["1dAVb", "RBBB", "LBBB", "SB", "AF", "ST"]
# Chosen by the authors on their validation set to maximise F1
# (generate_figures_and_tables.py in github.com/antonior92/automatic-ecg-diagnosis).
THRESHOLDS = [0.124, 0.07, 0.05, 0.278, 0.390, 0.174]
TOLERANCE = 1e-4
TEST_ZIP_URL = "https://zenodo.org/api/records/3765780/files/data.zip/content"
TEST_ZIP_MD5 = "cef8fe457abf4b8f66a34dc1269b4ced"
# Probabilities the authors published for their test set (pinned commit)
REFERENCE_URL = (
    "https://raw.githubusercontent.com/antonior92/automatic-ecg-diagnosis/"
    "403934867cea25a85b54faca025ac65b1ac18a45/dnn_predicts/model.npy"
)
REFERENCE_SHA256 = "125c30aa6dcaf18a91a285877c52ba0b0e2edcb7dfc4bc9cc099cacd9bea69bd"
LEADS = ["I", "II", "III", "aVL", "aVF", "aVR", "V1", "V2", "V3", "V4", "V5", "V6"]


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(url: str, target: Path, md5_hex: str | None = None, sha_hex: str | None = None) -> Path:
    """Download once into the output dir and check the published checksum."""
    def ok() -> bool:
        if not target.exists():
            return False
        if md5_hex:
            return md5(target) == md5_hex
        return sha256(target) == sha_hex

    if not ok():
        print(f"downloading {target.name} ...")
        urllib.request.urlretrieve(url, target)
    if not ok():
        sys.exit(f"{target.name}: checksum does not match the published one")
    return target


def check_against_authors(session: ort.InferenceSession, out: Path) -> float:
    """Largest difference to the authors' probabilities on their 827 test ECGs."""
    archive = fetch(TEST_ZIP_URL, out / "code-test.zip", md5_hex=TEST_ZIP_MD5)
    with zipfile.ZipFile(archive) as z:
        z.extract("data/ecg_tracings.hdf5", out / "code-test")
    with h5py.File(out / "code-test" / "data" / "ecg_tracings.hdf5", "r") as f:
        tracings = np.array(f["tracings"], dtype=np.float32)
    reference = np.load(fetch(REFERENCE_URL, out / "reference-model.npy", sha_hex=REFERENCE_SHA256))
    name = session.get_inputs()[0].name
    ours = np.concatenate(
        [session.run(None, {name: tracings[i : i + 32]})[0] for i in range(0, len(tracings), 32)]
    )
    return float(np.max(np.abs(ours - reference)))


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "model.zip"
    if not archive.exists() or md5(archive) != ZIP_MD5:
        print("downloading model.zip (336 MB) from Zenodo ...")
        urllib.request.urlretrieve(ZIP_URL, archive)
    if md5(archive) != ZIP_MD5:
        sys.exit("model.zip: MD5 does not match the Zenodo record")
    with zipfile.ZipFile(archive) as z:
        z.extract(MEMBER, out / "keras")
    keras_path = out / "keras" / MEMBER

    model = tf.keras.models.load_model(keras_path, compile=False)
    print(f"loaded {MEMBER}: input {model.input_shape}, output {model.output_shape}, "
          f"{model.count_params():,} parameters")

    spec = (tf.TensorSpec((None, 4096, 12), tf.float32, name="signal"),)
    onnx_path = out / "ribeiro2020.onnx"
    tf2onnx.convert.from_keras(model, input_signature=spec, opset=17, output_path=str(onnx_path))

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    rng = np.random.default_rng(0)
    t = np.arange(4096) / 400
    beats = np.zeros(4096, np.float32)
    for start in np.arange(0.5, 10, 0.8):  # 75/min, narrow spikes as QRS stand-ins
        beats += np.exp(-(((t - start) / 0.02) ** 2)).astype(np.float32)
    test_inputs = np.stack(
        [
            rng.normal(0, 1, (4096, 12)).astype(np.float32),
            np.repeat(beats[:, None], 12, axis=1),
        ]
    )
    keras_out = model.predict(test_inputs, verbose=0)
    onnx_out = session.run(None, {session.get_inputs()[0].name: test_inputs})[0]
    difference = float(np.max(np.abs(keras_out - onnx_out)))
    print(f"max |keras - onnx| = {difference:.2e}")
    if difference > TOLERANCE:
        sys.exit("ONNX output differs from Keras: conversion rejected")
    authors = check_against_authors(session, out)
    print(f"max |onnx - authors' published probabilities| on 827 test ECGs = {authors:.2e}")
    if authors > TOLERANCE:
        sys.exit("ONNX output differs from the authors' published predictions: conversion rejected")

    meta = {
        "name": "ribeiro2020-code",
        "title": "Automatic diagnosis of the 12-lead ECG (Ribeiro et al. 2020)",
        "citation": (
            "Ribeiro AH, Ribeiro MH, Paixão GMM, et al. Automatic diagnosis of the 12-lead ECG "
            "using a deep neural network. Nat Commun 11, 1760 (2020). "
            "https://doi.org/10.1038/s41467-020-15432-4"
        ),
        "weights": "https://doi.org/10.5281/zenodo.3765717",
        "license": "CC BY 4.0 (weights); converted to ONNX, otherwise unchanged",
        "training_data": "CODE study, Brazil (Telehealth Network of Minas Gerais); not PTB-XL",
        "source_member": MEMBER,
        "source_zip_md5": ZIP_MD5,
        "onnx_sha256": sha256(onnx_path),
        "input": {
            "name": session.get_inputs()[0].name,
            "shape": [None, 4096, 12],
            "sampling_rate_hz": 400,
            "unit": "mV",
            "padding": "zeros on both sides to 4096 samples",
            "leads": LEADS,
        },
        "labels": LABELS,
        "thresholds": THRESHOLDS,
        "converted": datetime.now(UTC).isoformat(timespec="seconds"),
        "tools": {"tensorflow": tf.__version__, "tf2onnx": tf2onnx.__version__, "onnxruntime": ort.__version__},
        "max_abs_difference_keras_onnx": difference,
        "max_abs_difference_authors_test_set": authors,
        "authors_reference": REFERENCE_URL,
        "parameters": int(model.count_params()),
    }
    (out / "model.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {onnx_path} ({onnx_path.stat().st_size / 1e6:.1f} MB) and model.json")


if __name__ == "__main__":
    main(sys.argv[1])
