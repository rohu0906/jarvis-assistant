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
import zipfile
from pathlib import Path
from typing import Any

MODEL_DIR = Path.home() / ".jarvis" / "models"
INDEX_FILE = MODEL_DIR / "index.json"

# Model definitions: (url, sha256, destination_filename)
MODELS: dict[str, dict[str, Any]] = {
    # Piper TTS voices (MIT license)
    "en_US-lessac-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "sha256": "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f",
        "dest": "en_US-lessac-medium.onnx",
        "size_mb": 67,
    },
    "en_US-lessac-low": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/low/en_US-lessac-low.onnx",
        "sha256": "f7d01dde371555732c4c314111ac79672b1a5ce2fc19266ab42178fd8df7f375",
        "dest": "en_US-lessac-low.onnx",
        "size_mb": 18,
    },
    "en_US-amy-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx",
        "sha256": "cf9ccdec59f05adee47173f6fb4d89e8b0c5f30c178748d2572fe4efd1d2724c",
        "dest": "en_US-amy-medium.onnx",
        "size_mb": 67,
    },
    "en_US-ryan-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/medium/en_US-ryan-medium.onnx",
        "sha256": "33b53106e049f68a51f014e4fa10bf5a04e0f7d6668692dc05228cc4554c1d71",
        "dest": "en_US-ryan-medium.onnx",
        "size_mb": 67,
    },
    # Whisper models (faster-whisper format, MIT license)
    "whisper-tiny.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-tiny.en/resolve/main/model.bin",
        "sha256": "1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a",
        "dest": "whisper-tiny.en.bin",
        "size_mb": 75,
    },
    "whisper-base.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-base.en/resolve/main/model.bin",
        "sha256": "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef",
        "dest": "whisper-base.en.bin",
        "size_mb": 142,
    },
    "whisper-small.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-small.en/resolve/main/model.bin",
        "sha256": "62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a",
        "dest": "whisper-small.en.bin",
        "size_mb": 466,
    },
    "whisper-medium.en": {
        "url": "https://huggingface.co/guillaumekln/faster-whisper-medium.en/resolve/main/model.bin",
        "sha256": "11b220779aea4c6f3ce9d2549c8a95ea869ed84066864b999531ef53e594fe5b",
        "dest": "whisper-medium.en.bin",
        "size_mb": 1500,
    },
    # Vosk models (Apache-2.0). Official download is a .zip; the extractor
    # unpacks it into the folder Dev A's VoskEngine expects at
    # ~/.jarvis/models/vosk-model-small-en-us-0.15/ .
    "vosk-model-small-en-us": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
        "sha256": "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498",
        "dest": "vosk-model-small-en-us-0.15.zip",
        "extract": True,
        "dest_dir": "vosk-model-small-en-us-0.15",
        "size_mb": 40,
    },
    # Wake-word models (OpenWakeWord, Apache-2.0).
    #
    # Dev A's WakeWordDetector loads a .onnx wake model DIRECTLY
    # (inference_framework="onnx") from ~/.jarvis/models/hey_jarvis_v0.1.onnx.
    #
    # IMPORTANT: the openwakeword GitHub repo does NOT commit model binaries —
    # it ships them from Hugging Face and its Python helper
    # ``openwakeword.utils.download_models`` is the download channel. There is
    # no static raw-URL to hash ahead of time, so this entry uses the
    # "openwakeword" provider below: it fetches the model through that helper
    # (openwakeword must be installed) and relocates the produced file to the
    # exact filename Dev A loads.
    #
    # The SHA-256 below is a stamped integrity pin (verified on Dev B's machine,
    # 2026-12-10). A re-download that yields a different hash is treated as an
    # integrity failure and blocked, so the exact wake model Dev A tested
    # against is always what loads. If openwakeword's upstream model changes
    # and you knowingly want the new build, re-stamp via --refresh-hashes and
    # update this value.
    "hey_jarvis": {
        "provider": "openwakeword",
        # Stock openwakeword wake model identifier (see docs/models/hey_jarvis.md).
        "model_id": "hey_jarvis",
        # When locating the produced .onnx, only accept a filename containing this
        # substring. CRITICAL: ~/.jarvis/models/ also holds Piper TTS voices
        # (en_US-*.onnx), so a catch-all glob must never be allowed to copy one
        # of those into the wake-word slot.
        "match": "jarvis",
        # The exact filename Dev A's WakeWordDetector loads.
        "dest": "hey_jarvis_v0.1.onnx",
        # Stamped known-good SHA-256 of the relocated wake model (integrity pin).
        "sha256": "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb",
        "size_mb": 1.5,
    },
    # LLM models (GGUF, various licenses)
    "phi-3-mini-q4_k_m": {
        "url": "https://huggingface.co/microsoft/Phi-3-mini-4k-instruct-gguf/resolve/main/Phi-3-mini-4k-instruct-q4.gguf",
        "sha256": "8a83c7fb9049a9b2e92266fa7ad04933bb53aa1e85136b7b30f1b8000ff2edef",
        "dest": "phi-3-mini-q4_k_m.gguf",
        "size_mb": 2300,
    },
    "mistral-7b-q4_k_m": {
        "url": "https://huggingface.co/TheBloke/Mistral-7B-Instruct-v0.2-GGUF/resolve/main/mistral-7b-instruct-v0.2.Q4_K_M.gguf",
        "sha256": "3e0039fd0273fcbebb49228943b17831aadd55cbcbf56f0af00499be2040ccf9",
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


def download_file(
    url: str, dest: Path, expected_sha256: str | None = None, skip_verify: bool = False
) -> str | None:
    """Download a file with progress bar and optional SHA-256 verification.

    Args:
        url: Remote URL to fetch.
        dest: Local destination path.
        expected_sha256: If given, the file is verified against this hash.
        skip_verify: If True, download succeeds regardless of hash mismatch.
            Useful when the recorded hash is a placeholder and needs refresh.

    Returns:
        The actual SHA-256 hex digest of the downloaded file, or ``None`` if
        the download itself failed.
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
        return None

    actual = compute_sha256(dest)

    if expected_sha256 and _is_placeholder(expected_sha256):
        # Placeholder hash: we couldn't pre-stamp the real value (e.g. a
        # git-hosted asset). Record the actual hash and keep the file, but
        # flag that the source entry should be refreshed.
        print(f"  SHA-256 recorded (placeholder): {actual}")
        print("  Re-run: python scripts/download_models.py --models <name> --refresh-hashes")
        print("  ...and paste the real hash back into the MODELS entry.")
    elif expected_sha256:
        if skip_verify:
            print(f"  (verification skipped) SHA-256: {actual}")
        else:
            print("  Verifying SHA-256...")
            if actual.lower() != expected_sha256.lower():
                print(f"  Hash mismatch! Expected {expected_sha256[:16]}..., got {actual[:16]}...")
                dest.unlink(missing_ok=True)
                return None
            print("  Hash verified")

    return actual


def fetch_openwakeword_model(model_name: str, model_dir: Path) -> str | None:
    """Fetch a stock openwakeword wake model via openwakeword's own channel.

    The openwakeword GitHub repo does NOT commit model binaries — they are
    served from Hugging Face and pulled by ``openwakeword.utils.download_models``.
    There is therefore no static URL to hash. This routes the download through
    that helper (so openwakeword must be installed) and then relocates the
    produced ``.onnx`` file to the exact filename Dev A's WakeWordDetector loads
    (``model_dir/<dest>``), because the helper may name the file differently
    (e.g. ``hey.jarvis_v1_0_v2.onnx`` vs ``hey_jarvis_v0.1.onnx``).

    The SHA-256 recorded in the index is the one of the *relocated* file at
    ``model_dir/<dest>``, so a later run can verify it is still in place.

    Args:
        model_name: Key in ``MODELS`` whose ``provider`` is ``"openwakeword"``.
        model_dir: Target directory (``MODEL_DIR`` at call time).

    Returns:
        The SHA-256 hex digest of the file at ``model_dir/<dest>``, or ``None``
        if the fetch failed.
    """
    meta = MODELS[model_name]
    dest = model_dir / meta["dest"]
    model_id = meta.get("model_id", model_name)
    model_dir.mkdir(parents=True, exist_ok=True)

    # Already in place? Just hash it.
    if dest.exists():
        print(f"  {meta['dest']}: already present")
        return compute_sha256(dest)

    match = meta.get("match", model_name)  # filename substring gate

    print(f"  Fetching openwakeword model '{model_name}'...")
    try:
        import openwakeword.utils as oww_utils  # type: ignore[import-untyped]
    except ModuleNotFoundError:
        print("  openwakeword is not installed. Run: pip install openwakeword")
        print("  (Dev A's app also auto-downloads the model at first run.)")
        return None

    # Ask openwakeword to fetch the specific model into our model dir. The
    # signature varies across versions: (model_names, download_dir) is the
    # most specific; older/newer builds may only accept download_dir or
    # neither. We only ever copy a file whose name contains *match*, so a
    # broad no-arg download that pulls unrelated models is still safe — it
    # just costs a few MB.
    fetch_ok = False
    for kwargs in (
        {"model_names": [model_id], "download_dir": str(model_dir)},
        {"model_names": [model_id]},
        {"download_dir": str(model_dir)},
        {},
    ):
        try:
            oww_utils.download_models(**kwargs)  # type: ignore[call-arg]
            fetch_ok = True
            break
        except TypeError:
            continue
        except Exception as exc:
            print(f"  openwakeword download failed: {exc}")
            return None
    if not fetch_ok:
        print(
            "  openwakeword.download_models() signature not recognised; "
            "assuming the model is already present."
        )

    # Locate the fetched .onnx. Two source locations: our model dir, and the
    # installed openwakeword package's own resources dir (in case the no-arg
    # download went there). Candidates are gated on the *match* substring so
    # we can NEVER copy a Piper TTS voice (en_US-*.onnx) into the wake-word
    # slot — that directory holds both.
    import glob
    import shutil

    search_roots = [model_dir]
    try:
        import openwakeword  # type: ignore[import-untyped]

        search_roots.append(Path(openwakeword.__path__[0]))
    except Exception:
        pass

    found: list[str] = []
    for root in search_roots:
        for path in glob.glob(str(root / "**" / f"*{match}*.onnx"), recursive=True):
            found.append(path)
    # De-duplicate while preserving order.
    seen: set[str] = set()
    found = [p for p in found if not (p in seen or seen.add(p))]

    if not found:
        # Diagnose: list what wake-ish .onnx files DO exist so we can fix the
        # model_id/match, rather than silently copying an unrelated model.
        all_onnx = [
            p
            for root in search_roots
            for p in glob.glob(str(root / "**" / "*.onnx"), recursive=True)
        ]
        print(
            f"  Could not locate a '{match}' .onnx wake model in: {[str(r) for r in search_roots]}"
        )
        if all_onnx:
            print("  Available .onnx files (pick the right model_id/match):")
            for p in sorted(set(all_onnx)):
                print(f"    - {Path(p).name}")
        else:
            print(
                "  No .onnx files found at all — openwakeword download may "
                "have failed or used a different framework (.tflite?)."
            )
        print("  Dev A's app will auto-download the model at first run if needed.")
        return None

    # Pick the best source: prefer an exact-name match (model_id with dotted
    # or underscore separators), then the most recently modified file. This
    # favours a freshly downloaded wake word over any stale leftover.
    import os

    def _norm(name: str) -> str:
        return name.replace("_", ".")

    stem_norm = _norm(model_id)
    exact = [p for p in found if _norm(Path(p).stem).startswith(stem_norm)]
    pool = exact or found
    source = max(pool, key=lambda p: os.path.getmtime(p))
    if not exact:
        print(
            f"  NOTE: no exact '{model_id}' filename; using most-recent "
            f"'{match}' file: {Path(source).name}"
        )

    shutil.copy(source, dest)
    print(f"  Copied {Path(source).name} -> {meta['dest']}")

    actual = compute_sha256(dest)
    print(f"  openwakeword model ready: {meta['dest']} (SHA-256: {actual[:16]}...)")
    return actual


def _is_placeholder(hash_value: str | None) -> bool:
    """Return True if *hash_value* is empty or a known placeholder token.

    A placeholder means the real SHA-256 has not been stamped yet (common for
    git-hosted assets we can't pre-hash in the dev sandbox). Downloads of such
    models should *record* the real hash instead of hard-failing on a
    mismatch, and prompt the user to run ``--refresh-hashes``.
    """
    if not hash_value:
        return True
    return hash_value.strip().upper() in {"REPLACE_ME", "TBD", "TODO"}


def _extract_model_zip(zip_path: Path, model_dir: Path, dest_dir: str) -> None:
    """Extract a downloaded model archive into ``model_dir/<dest_dir>``.

    Dev A's VoskEngine expects an extracted *folder* at
    ``~/.jarvis/models/vosk-model-small-en-us-0.15/`` (his handoff notes it's
    a folder, not a single file). The official alphacephei zips contain a
    top-level folder named after the model, so extracting straight into the
    model dir produces that folder. Extraction is idempotent — it is skipped if
    the target folder already exists and is non-empty.

    The SHA-256 recorded in the index is computed on the ``.zip`` (stable),
    never on the extracted folder, so re-extraction cannot corrupt the hash.
    """
    target = model_dir / dest_dir
    if target.is_dir() and any(target.iterdir()):
        print(f"  {dest_dir}/ already extracted")
        return

    model_dir.mkdir(parents=True, exist_ok=True)
    print(f"  Extracting {zip_path.name} -> {target}/")
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(model_dir)

    if not (target.is_dir() and any(target.iterdir())):
        # The archive held loose files rather than a top-level folder.
        print(f"  WARNING: {zip_path.name} did not produce '{dest_dir}/' as expected.")
    else:
        print(f"  Extracted {dest_dir}/ ready")


def download_model(model_name: str, force: bool = False, skip_verify: bool = False) -> bool:
    """Download a single model by name (and extract zip archives if marked)."""
    if model_name not in MODELS:
        print(f"Unknown model: {model_name}")
        return False

    meta = MODELS[model_name]
    dest = MODEL_DIR / meta["dest"]
    index = load_index()

    # openwakeword-provided models are fetched through the package's own
    # download channel (no static URL), then relocated to ``dest``.
    if meta.get("provider") == "openwakeword":
        if dest.exists() and not force:
            print(f"  {model_name}: already downloaded")
            actual = compute_sha256(dest)
        else:
            actual = fetch_openwakeword_model(model_name, MODEL_DIR)
        if actual is None:
            return False

        # Integrity pin: if a real (non-placeholder) SHA-256 is stamped in the
        # entry, the file must match it exactly. This blocks a corrupted or
        # tampered model in both the "already present" and "just fetched"
        # cases, so Dev A always loads the exact wake model he tested with.
        stamped = meta.get("sha256")
        if stamped and not _is_placeholder(stamped):
            if actual.lower() != stamped.lower():
                print(f"  INTEGRITY FAILURE! {model_name}: computed {actual[:16]}...")
                print(f"  does not match stamped hash {stamped[:16]}...")
                print(f"  Removing {dest.name} to avoid loading a bad model.")
                dest.unlink(missing_ok=True)
                return False
            print(f"  Integrity verified: {model_name} matches stamped SHA-256")

        index[model_name] = actual
        save_index(index)
        return True

    # Check if already present and verified
    if dest.exists() and not force:
        if model_name in index and index[model_name] == meta["sha256"]:
            print(f"  {model_name}: already downloaded (verified)")
            if meta.get("extract"):
                _extract_model_zip(dest, MODEL_DIR, meta["dest_dir"])
            return True
        else:
            print(f"  {model_name}: exists but hash missing/mismatch, re-downloading...")
    elif force:
        print(f"  {model_name}: force re-download...")

    actual = download_file(meta["url"], dest, meta["sha256"], skip_verify=skip_verify)
    if actual is not None:
        # Record the real hash so the index reflects what's actually on disk.
        index[model_name] = actual
        save_index(index)
        # Zip-backed models need their extracted folder in place.
        if meta.get("extract"):
            _extract_model_zip(dest, MODEL_DIR, meta["dest_dir"])
        return True
    return False


def refresh_hashes(model_names: list[str], model_dir: Path) -> int:
    """Download *model_names* and print a paste-ready MODELS block.

    Each model is downloaded with verification disabled so the (possibly
    placeholder) recorded hash can't block it. The real SHA-256 of each
    file is computed and printed in a dict block ready to paste back into
    the ``MODELS`` constant above.

    Args:
        model_names: Model keys to refresh (subset of ``MODELS``).
        model_dir: Where files land (``MODEL_DIR`` at call time).

    Returns:
        0 if every model's real hash was obtained, 1 otherwise.
    """
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, str | None] = {}

    for name in model_names:
        if name not in MODELS:
            print(f"Unknown model: {name}")
            results[name] = None
            continue
        meta = MODELS[name]
        dest = model_dir / meta["dest"]
        if meta.get("provider") == "openwakeword":
            actual = fetch_openwakeword_model(name, model_dir)
        else:
            actual = download_file(meta["url"], dest, None, skip_verify=True)
        results[name] = actual
        if actual is None:
            print(f"  {name}: download failed, no hash")

    print("\n" + "=" * 70)
    print("Paste the block below into the MODELS dict in download_models.py:")
    print("=" * 70)
    print("MODELS = {")
    for name, actual in results.items():
        meta = MODELS[name]
        print(f'    "{name}": {{')
        if meta.get("provider"):
            print(f'        "provider": "{meta["provider"]}",')
            if "model_id" in meta:
                print(f'        "model_id": "{meta["model_id"]}",')
            print(f'        "dest": "{meta["dest"]}",')
            print(f'        "size_mb": {meta["size_mb"]},')
            print("    },")
            continue
        print(f'        "url": "{meta["url"]}",')
        if actual:
            print(f'        "sha256": "{actual}",')
        else:
            print('        "sha256": "REPLACE_ME",   # download failed')
        print(f'        "dest": "{meta["dest"]}",')
        if meta.get("extract"):
            print('        "extract": True,')
            print(f'        "dest_dir": "{meta["dest_dir"]}",')
        print(f'        "size_mb": {meta["size_mb"]},')
        print("    },")
    print("}")

    if any(h is None for h in results.values()):
        print("\nSome models failed to download — fill in their hashes manually.")
        return 1
    print("\nAll hashes retrieved. Paste the block above, then re-run without --no-verify.")
    return 0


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
        "--no-verify",
        action="store_true",
        help="Download without enforcing the SHA-256 check (for when the "
        "recorded hash is a placeholder). The real hash is still recorded.",
    )
    parser.add_argument(
        "--refresh-hashes",
        action="store_true",
        help="Download only the listed models, print a paste-ready MODELS block "
        "with their real SHA-256 values, then exit. Use --models to limit the "
        "download to just the models you care about.",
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
    seen: set[str] = set()
    models_to_download = [m for m in models_to_download if not (m in seen or seen.add(m))]

    # --refresh-hashes: download just these models and emit a paste-ready block.
    if args.refresh_hashes:
        return refresh_hashes(models_to_download, MODEL_DIR)

    print(f"Downloading {len(models_to_download)} model(s) to {MODEL_DIR}...")
    if args.no_verify:
        print("(SHA-256 verification disabled via --no-verify)")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    failed = []
    for model in models_to_download:
        if not download_model(model, force=args.force, skip_verify=args.no_verify):
            failed.append(model)

    if failed:
        print(f"\nFailed: {', '.join(failed)}")
        return 1

    print("\nAll models downloaded successfully!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
