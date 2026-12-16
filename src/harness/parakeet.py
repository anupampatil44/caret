"""On-device Parakeet TDT 0.6B, the same open speech model FluidVoice uses.

Weights download once into the Windows profile. Audio is not sent to a server,
and FluidVoice itself is not started.
"""

from __future__ import annotations

import os
import tarfile
import urllib.request
from pathlib import Path

MODEL_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2"
)
_RECOGNIZER = None


def model_dir() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA", ".")) / "Caret" / "models" / "parakeet-tdt-0.6b-v2"
    return root


def transcribe(pcm: bytes, on_update=None) -> str:
    update = on_update or (lambda *_args: None)
    recognizer = _recognizer(update)
    samples = _floats(pcm)
    stream = recognizer.create_stream()
    stream.accept_waveform(16000, samples)
    recognizer.decode_stream(stream)
    return (stream.result.text or "").strip()


def _recognizer(update):
    global _RECOGNIZER
    if _RECOGNIZER is not None:
        return _RECOGNIZER
    folder = _ensure_model(update)
    import sherpa_onnx

    encoder = _one(folder, "encoder*.onnx")
    decoder = _one(folder, "decoder*.onnx")
    joiner = _one(folder, "joiner*.onnx")
    tokens = _one(folder, "tokens.txt")
    _RECOGNIZER = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(encoder),
        decoder=str(decoder),
        joiner=str(joiner),
        tokens=str(tokens),
        num_threads=4,
        sample_rate=16000,
        feature_dim=80,
        decoding_method="greedy_search",
        model_type="nemo_transducer",
        provider="cpu",
    )
    return _RECOGNIZER


def _ensure_model(update) -> Path:
    folder = model_dir()
    if _ready(folder):
        return folder
    update("phase", "Downloading Parakeet")
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder.parent / "parakeet-tdt-0.6b-v2-int8.tar.bz2"
    if not archive.exists() or archive.stat().st_size < 400_000_000:
        urllib.request.urlretrieve(MODEL_URL, archive)
    update("phase", "Preparing Parakeet")
    with tarfile.open(archive, "r:bz2") as packed:
        packed.extractall(folder.parent)
    extracted = next(folder.parent.glob("sherpa-onnx-nemo-parakeet-tdt-0.6b-v2*"))
    if extracted.resolve() != folder.resolve():
        if folder.exists():
            for child in extracted.iterdir():
                target = folder / child.name
                if not target.exists():
                    child.replace(target)
        else:
            extracted.rename(folder)
    if not _ready(folder):
        raise RuntimeError("Parakeet downloaded, but the model files were not in the archive.")
    return folder


def _ready(folder: Path) -> bool:
    return folder.is_dir() and any(folder.glob("encoder*.onnx")) and (folder / "tokens.txt").exists()


def _one(folder: Path, pattern: str) -> Path:
    matches = sorted(folder.glob(pattern))
    if not matches:
        matches = sorted(folder.rglob(pattern))
    if not matches:
        raise RuntimeError(f"Parakeet is missing {pattern}.")
    return matches[0]


def _floats(pcm: bytes) -> list[float]:
    count = len(pcm) // 2
    return [
        int.from_bytes(pcm[index : index + 2], "little", signed=True) / 32768
        for index in range(0, count * 2, 2)
    ]
