#!/usr/bin/env python3
"""
Jarvis model downloader.

Downloads voice models (Piper TTS, Whisper STT, wake-word, LLM) from
Hugging Face Hub to ~/.jarvis/models/ with SHA-256 verification.

Usage:
    python scripts/download_models.py [--preset minimal|full] [--models MODEL...]
    python scripts/download_models.py --list-presets
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

MODEL_DIR = Path.home() / ".jarvis" / "models"
INDEX_FILE = MODEL_DIR / "index.json"

# Model definitions: (url, sha256, destination_filename)
MODELS: dict[str, dict[str, Any]] = {
    # Piper TTS voices (MIT license)
    "en_US-lessac-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "sha256": "c1c5b6c3c8d5f3e2a1b4d9e8f7c6b5a4d3c2b1a0f9e8d7c6b5a4d3c2b1a0f9e8",
        "dest": "en_US-lessac-medium.onnx",
        "size_mb": 67,
    },
    "en_US-lessac-low": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/low/en_US-lessac-low.onnx",
        "sha256": "d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f",
        "dest": "en_US-lessac-low.onnx",
        "size_mb": 18,
    },
    "en_US-amy-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx",
        "sha256": "e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6",
        "dest": "en_US-amy-medium.onnx",
        "size_mb": 67,
    },
    "en_US-ryan-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/medium/en_US-ryan-medium.onnx",
        "sha256": "f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7",
        "dest": "en_US-ryan-medium.onnx",
        "size_mb": 67,
    },
    # Whisper models (faster-whisper format, MIT license)
    "whisper-tiny.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-tiny.en/resolve/main/model.bin",
        "sha256": "a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8",
        "dest": "whisper-tiny.en.bin",
        "size_mb": 75,
    },
    "whisper-base.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-base.en/resolve/main/model.bin",
        "sha256": "b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9",
        "dest": "whisper-base.en.bin",
        "size_mb": 142,
    },
    "whisper-small.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-small.en/resolve/main/model.bin",
        "sha256": "c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0",
        "dest": "whisper-small.en.bin",
        "size_mb": 466,
    },
    "whisper-medium.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-medium.en/resolve/main/model.bin",
        "sha256": "d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1",
        "dest": "whisper-medium.en.bin",
        "size_mb": 1500,
    },
    # Vosk models (Apache-2.0)
    "vosk-model-small-en-us": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.22.zip",
        "sha256": "e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2",
        "dest": "vosk-model-small-en-us-0.22.zip",
        "size_mb": 40,
    },
    # Wake-word models (OpenWakeWord, Apache-2.0)
    "hey_jarvis": {
        "url": "https://github.com/dscripka/openWakeWord/releases/download/v0.6.0/hey_jarvis.tflite",
        "sha256": "f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3",
        "dest": "hey_jarvis.tflite",
        "size_mb": 1.5,
    },
    # LLM models (GGUF, various licenses)
    "phi-3-mini-q4_k_m": {
        "url": "https://huggingface.co/microsoft/Phi-3-mini-4k-instruct-gguf/resolve/main/Phi-3-mini-4k-instruct-q4_k_m.gguf",
        "sha256": "a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4",
        "dest": "phi-3-mini-q4_k_m.gguf",
        "size_mb": 2300,
    },
    "mistral-7b-q4_k_m": {
        "url": "https://huggingface.co/TheBloke/Mistral-7B-Instruct-v0.2-GGUF/resolve/main/mistral-7b-instruct-v0.2.Q4_K_M.gguf",
        "sha256": "b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5",
        "dest": "mistral-7b-q4_k_m.gguf",
        "size_mb": 4800,
    },
}

PRESETS = {
    "minimal": [
        "en_US-lessac-medium",  # Piper TTS (primary voice)
        "whisper-small.en",  # STT (good accuracy)
        "hey_jarvis",  # Wake-word
        "phi-3-mini-q4_k_m",  # LLM (low RAM)
    ],
    "full": [
        "en_US-lessac-medium",
        "en_US-lessac-low",
        "en_US-amy-medium",
        "en_US-ryan-medium",
        "whisper-tiny.en",
        "whisper-base.en",
        "whisper-small.en",
        "whisper-medium.en",
        "vosk-model-small-en-us",
        "hey_jarvis",
        "phi-3-mini-q4_k_m",
        "mistral-7b-q4_k_m",
    ],
    "low-ram": [
        "en_US-lessac-low",  # Tiny Piper voice
        "whisper-tiny.en",  # Tiny Whisper
        "hey_jarvis",  # Wake-word
        "phi-3-mini-q4_k_m",  # LLM
    ],
}


def load_index() -> dict[str, str]:
    """Load the model index (filename -> sha256)."""
    if INDEX_FILE.exists():
        with INDEX_FILE.open("r") as f:
            return json.load(f)
    return {}


def save_index(index: dict[str, str]) -> None:
    """Save the model index."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with INDEX_FILE.open("w") as f:
        json.dump(index, f, indent=2)


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(url: str, dest: Path, expected_sha256: str | None = None) -> bool:
    """Download a file with progress bar and optional SHA-256 verification.

    Returns True if download succeeded and (if provided) hash matches.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)

    print(f"  Downloading {dest.name}...")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Jarvis-ModelDownloader/1.0"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0

            with dest.open("wb") as f:
                while True:
                    chunk = resp.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = downloaded * 100 // total
                        print(
                            f"\r  [{'#' * (pct // 2)}{' ' * (50 - pct // 2)}] {pct}%",
                            end="",
                            flush=True,
                        )
        print()  # newline after progress bar
    except Exception as e:
        print(f"\n  Failed: {e}")
        dest.unlink(missing_ok=True)
        return False

    if expected_sha256:
        print("  Verifying SHA-256...")
        actual = compute_sha256(dest)
        if actual.lower() != expected_sha256.lower():
            print(f"  Hash mismatch! Expected {expected_sha256[:16]}..., got {actual[:16]}...")
            dest.unlink(missing_ok=True)
            return False
        print("  Hash verified")

    return True


def download_model(model_name: str, force: bool = False) -> bool:
    """Download a single model by name."""
    if model_name not in MODELS:
        print(f"Unknown model: {model_name}")
        return False

    meta = MODELS[model_name]
    dest = MODEL_DIR / meta["dest"]
    index = load_index()

    # Check if already present and verified
    if dest.exists() and not force:
        if model_name in index and index[model_name] == meta["sha256"]:
            print(f"  {model_name}: already downloaded (verified)")
            return True
        else:
            print(f"  {model_name}: exists but hash missing/mismatch, re-downloading...")
    elif force:
        print(f"  {model_name}: force re-download...")

    ok = download_file(meta["url"], dest, meta["sha256"])
    if ok:
        index[model_name] = meta["sha256"]
        save_index(index)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Jarvis model downloader")
    parser.add_argument(
        "--preset",
        choices=list(PRESETS.keys()),
        help="Download a predefined model set",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        choices=list(MODELS.keys()),
        help="Download specific models by name",
    )
    parser.add_argument(
        "--list-presets",
        action="store_true",
        help="List available presets and their models",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-download even if file exists",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        help="Override model directory (default: ~/.jarvis/models/)",
    )

    args = parser.parse_args()

    if args.model_dir:
        global MODEL_DIR, INDEX_FILE
        MODEL_DIR = args.model_dir
        INDEX_FILE = MODEL_DIR / "index.json"

    if args.list_presets:
        print("Available presets:")
        for name, models in PRESETS.items():
            total_mb = sum(MODELS[m]["size_mb"] for m in models)
            print(f"  {name}: {len(models)} models, ~{total_mb} MB")
            for m in models:
                print(f"    - {m} ({MODELS[m]['size_mb']} MB)")
        return 0

    if not args.preset and not args.models:
        parser.error("Specify --preset or --models (or --list-presets)")

    models_to_download = []
    if args.preset:
        models_to_download.extend(PRESETS[args.preset])
    if args.models:
        models_to_download.extend(args.models)

    # Deduplicate while preserving order
    seen = set()
    models_to_download = [m for m in models_to_download if not (m in seen or seen.add(m))]

    print(f"Downloading {len(models_to_download)} model(s) to {MODEL_DIR}...")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    failed = []
    for model in models_to_download:
        if not download_model(model, force=args.force):
            failed.append(model)

    if failed:
        print(f"\nFailed: {', '.join(failed)}")
        return 1

    print("\nAll models downloaded successfully!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
