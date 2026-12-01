# Technology Stack Recommendation
## Jarvis — Free & Open-Source Only

**Version:** 1.0.0  
**Date:** 2026-10-05

---

## 1. Guiding Principles

1. **Zero cost at runtime** — no API calls, no subscriptions.
2. **License compatibility** — all libraries must be MIT, Apache-2.0, BSD-2, BSD-3, or MPL-2.0. No GPL-only libraries mixed with non-GPL code (use LGPL where needed, clearly noted).
3. **Cross-platform** — Windows 10/11, macOS 12+, Ubuntu 20.04+/Fedora 36+/Arch.
4. **Commodity hardware** — functional on 4 GB RAM, CPU-only; GPU-accelerated where available.

---

## 2. Language & Runtime

| Layer | Choice | Version | Rationale |
|---|---|---|---|
| Primary language | **Python** | 3.11+ | Broadest library ecosystem for audio, ML, and system APIs; excellent cross-platform support |
| UI layer | **Python + Dear PyGui** or **Tauri (Rust + TypeScript)** | DPG 1.11+ / Tauri 2.x | DPG is lightweight; Tauri option for a richer web-based UI with minimal overhead |
| Build & packaging | **PyInstaller** + **Nuitka** (optional) | 6.x / 2.x | Creates single-file executables for all three platforms |
| Config format | **YAML** (via `ruamel.yaml`) | 0.18+ | Human-readable, comment-preserving; safer than TOML for nested config |

> **Decision note:** Python 3.11 is chosen over 3.12+ for broader library binary compatibility on the three platforms as of 2026.

---

## 3. Speech-to-Text (STT)

| Library | Model | License | Pros | Cons |
|---|---|---|---|---|
| **Whisper.cpp** (via `pywhispercpp`) | `small.en` (464 MB), `medium` (1.5 GB) | MIT | Best accuracy, fast with CPU AVX2, well-maintained | Larger model = more RAM |
| **Vosk** | `vosk-model-small-en-us` (40 MB) | Apache-2.0 | Tiny footprint, works on 2 GB RAM, real-time streaming | Lower accuracy than Whisper |
| **faster-whisper** | `base` / `small` GGML | MIT | 4× faster than OpenAI Whisper, int8 quantisation | Requires ctranslate2 binary |

**Recommended primary:** `faster-whisper` with `small.en` model  
**Fallback (low-RAM devices):** Vosk `vosk-model-small-en-us-0.22`

```bash
pip install faster-whisper==1.0.3
# Model download (one-time, ~244 MB):
python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
```

---

## 4. Wake-Word Detection

| Library | License | Accuracy | CPU Usage |
|---|---|---|---|
| **OpenWakeWord** | Apache-2.0 | Good (custom model trainable) | ~2% on modern CPU |
| **Porcupine Community** | Apache-2.0 (community tier) | Excellent | ~1% | 
| **Precise-Lite** | Apache-2.0 | Moderate | ~3% |

**Recommended:** `openwakeword` — fully offline, trainable without Picovoice account, Apache-2.0.

```bash
pip install openwakeword==0.6.0
```

Pre-trained model: `hey_jarvis` (community-trained, available in the repo's `models/` directory).

---

## 5. Text-to-Speech (TTS)

| Library | License | Voice Quality | Latency (CPU) |
|---|---|---|---|
| **Piper TTS** | MIT | High (VITS neural) | ~150 ms for 10-word sentence |
| **Coqui TTS** (XTTS-v2) | MPL-2.0 | Very high (cloneable) | ~400 ms |
| **espeak-ng** | GPL-3.0 | Robotic | <10 ms |

**Recommended:** `piper-tts` — best balance of voice quality, latency, and license.  
Note: espeak-ng is GPL-3.0; if used, the entire binary distribution must be GPL-3.0 — avoid mixing unless distributing under GPL.

```bash
pip install piper-tts==1.2.0
# Voice download (one-time, ~67 MB):
# https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
```

---

## 6. Intent Classification & NLP

| Library | License | Use |
|---|---|---|
| **spaCy** | MIT | Named entity recognition, tokenisation |
| **sentence-transformers** | Apache-2.0 | Semantic similarity for fuzzy intent matching |
| **rapidfuzz** | MIT | Fast fuzzy string matching for app/file names |
| **lark** | MIT | Grammar-based command parsing for structured commands |

**Primary approach:** Hybrid — regex/rule patterns for deterministic commands (80% of traffic), sentence-transformers embedding similarity for ambiguous input, LLM fallback for open-ended queries.

```bash
pip install spacy==3.7.4 sentence-transformers==3.0.1 rapidfuzz==3.9.0 lark==1.1.9
python -m spacy download en_core_web_sm
```

---

## 7. Local LLM

| Library | Model | License | RAM (Q4) |
|---|---|---|---|
| **llama-cpp-python** | MIT | Llama 3.2 3B GGUF (Q4_K_M) | ~2.5 GB |
| **llama-cpp-python** | MIT | Mistral 7B GGUF (Q4_K_M) | ~4.8 GB |
| **llama-cpp-python** | MIT | Phi-3-mini GGUF (Q4_K_M) | ~2.2 GB |

**Recommended default:** Phi-3-mini Q4_K_M — best quality-per-RAM for 4 GB machines.  
**High-RAM option:** Mistral 7B Q4_K_M for richer responses.

Models are available from Hugging Face (TheBloke / bartowski repos) under their respective community licenses (Llama 3.2 Community License, Apache-2.0 for Mistral/Phi).

```bash
pip install llama-cpp-python==0.2.90 --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
```

llama.cpp is run as an embedded server on `127.0.0.1:8080` (no external exposure).

---

## 8. Audio I/O

| Library | License | Use |
|---|---|---|
| **sounddevice** | MIT | Cross-platform audio capture & playback |
| **PyAudio** | MIT | Alternative audio backend |
| **webrtcvad** | BSD-3 | Voice Activity Detection (end-of-utterance) |
| **silero-vad** | MIT | DNN-based VAD (more accurate, slightly heavier) |

**Recommended:** `sounddevice` + `silero-vad`

```bash
pip install sounddevice==0.4.7 silero-vad==5.1.2
```

---

## 9. GUI

| Framework | License | Pros | Cons |
|---|---|---|---|
| **Dear PyGui** | MIT | GPU-accelerated, immediate-mode, tiny binary | Non-native look |
| **PyQt6** | GPL-3.0 / commercial | Native look, rich widgets | GPL licensing constraint |
| **Tkinter** | PSF (permissive) | Ships with Python | Dated appearance |
| **Tauri** | MIT/Apache-2.0 | Web-tech UI, very small binary | Requires Rust toolchain |

**Recommended:** Dear PyGui for main overlay; `pystray` (MIT) for system tray on all three platforms.

```bash
pip install dearpygui==1.11.1 pystray==0.19.5 Pillow==10.4.0
```

---

## 10. Data Persistence

| Component | Technology | License | Notes |
|---|---|---|---|
| Command history & audit log | **SQLite** via `sqlite3` stdlib | Public domain | Built into Python, zero extra deps |
| Configuration | **YAML** via `ruamel.yaml` | MIT | Comment-preserving round-trip |
| Plugin state | SQLite (same DB, separate tables) | — | Avoids multiple DB files |
| Model cache index | JSON file | — | Tracks downloaded model checksums |

---

## 11. System Integration

| Platform | Library / Method | License |
|---|---|---|
| Windows | `ctypes` + `winreg`, `pywin32` | PSF / MIT |
| macOS | `subprocess` + `appscript` or `pyobjc-core` | MIT |
| Linux | `subprocess` + `dbus-python` or `xdg-open` | MIT / LGPL |
| Cross-platform app launcher | `shutil.which` + platform detection | stdlib |

```bash
pip install pywin32==306; # Windows only
pip install pyobjc-core==10.3; # macOS only
pip install dbus-python==1.3.2; # Linux only
```

---

## 12. Development Toolchain

| Tool | Purpose | License |
|---|---|---|
| **uv** (Astral) | Fast Python package/env manager | MIT |
| **pytest** | Unit & integration testing | MIT |
| **pytest-cov** | Coverage reporting | MIT |
| **ruff** | Linting + formatting (replaces flake8 + black) | MIT |
| **mypy** | Static type checking | MIT |
| **pre-commit** | Git hooks for lint/format on commit | MIT |
| **GitHub Actions** | CI/CD (free for public repos) | — |
| **MkDocs + Material** | Documentation site (GitHub Pages) | MIT |

```bash
pip install pytest==8.2.2 pytest-cov==5.0.0 ruff==0.5.4 mypy==1.11.0 pre-commit==3.8.0
```

---

## 13. Hosting & Distribution

| Need | Platform | Cost | Notes |
|---|---|---|---|
| Source code repository | **GitHub** | Free (public) | Best CI ecosystem, Issues, Discussions |
| Documentation site | **GitHub Pages** + MkDocs | Free | Auto-deploy from `docs/` branch |
| Binary releases | **GitHub Releases** | Free | Upload PyInstaller artifacts via Actions |
| Model distribution | **Hugging Face Hub** (community) | Free | CDN-backed, versioned model files |
| Container images | **GitHub Container Registry (ghcr.io)** | Free (public) | Optional Docker image for power users |

**Recommendation: GitHub** remains the best single-platform choice — it unifies code, CI/CD (Actions), docs (Pages), releases, and container registry at zero cost for open-source projects.

> Alternative worth noting: **Codeberg** (Forgejo-based, EU-hosted) is a strong privacy-first alternative if the team prefers EU jurisdiction. However its CI (Forgejo Actions) is less mature than GitHub Actions and has smaller community discovery.

---

## 14. Full Dependency Summary

```toml
# pyproject.toml (uv/pip-compatible)
[project]
name = "jarvis-assistant"
version = "1.0.0"
requires-python = ">=3.11"
dependencies = [
    "faster-whisper==1.0.3",
    "openwakeword==0.6.0",
    "piper-tts==1.2.0",
    "sounddevice==0.4.7",
    "silero-vad==5.1.2",
    "spacy==3.7.4",
    "sentence-transformers==3.0.1",
    "rapidfuzz==3.9.0",
    "lark==1.1.9",
    "llama-cpp-python==0.2.90",
    "dearpygui==1.11.1",
    "pystray==0.19.5",
    "Pillow==10.4.0",
    "ruamel.yaml==0.18.6",
    "requests==2.32.3",   # localhost HTTP to llama.cpp server only
]

[project.optional-dependencies]
dev = [
    "pytest==8.2.2",
    "pytest-cov==5.0.0",
    "ruff==0.5.4",
    "mypy==1.11.0",
    "pre-commit==3.8.0",
]
```

---

## Key Takeaways

- Python 3.11 is the lingua franca, with platform-specific system libraries added per OS.
- `faster-whisper` + `openwakeword` + `piper-tts` form the best accuracy/latency/license tradeoff for the voice pipeline.
- `llama-cpp-python` handles local LLM with Phi-3-mini as the default low-RAM model.
- Dear PyGui + pystray deliver a cross-platform GUI without GPL license exposure.
- GitHub is the recommended hosting platform for code, CI, docs, releases, and model pointers.
- All pinned versions are exact to ensure reproducible installs; use `uv lock` or `pip-compile` to generate a full lockfile.
