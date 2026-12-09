# Installation

## Prerequisites

- Python 3.11+ (3.12 works; 3.13 not yet tested)
- 8 GB+ RAM (16 GB recommended for LLM)
- 10 GB+ free disk space (models + dependencies)
- An internet connection for the one-time model download (after that, Jarvis runs fully offline)

## Windows

```bash
# 1. Install Python 3.11 from python.org
# 2. Clone the repo
git clone https://github.com/your-org/jarvis.git
cd jarvis

# 3. Create and activate venv
python -m venv .venv
.venv/Scripts/activate

# 4. Install with extras
pip install -e ".[voice,llm,dev]"

# 5. Download models
python scripts/download_models.py --preset minimal

# 6. Run
python -m jarvis
```

> **Windows + Piper TTS:** the `voice` extra installs `piper-tts==1.9.0`, which ships
> a prebuilt `win_amd64` wheel (espeak-ng is bundled). Older `piper-tts` releases
> (≤1.2.0) depend on `piper-phonemize`, which has **no Windows wheel** and will fail
> with `No matching distribution found for piper-phonemize`. If you're on an old pin,
> either bump to `piper-tts>=1.4.2` or grab the wheel directly:
>
> ```bash
> pip install "https://github.com/OHF-Voice/piper1-gpl/releases/download/v1.9.0/piper_tts-1.9.0-cp39-abi3-win_amd64.whl"
> ```

## macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[voice,llm,dev]"
python scripts/download_models.py --preset minimal
python -m jarvis
```

## Linux (Ubuntu / Fedora / Arch)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[voice,llm,dev]"
python scripts/download_models.py --preset minimal
python -m jarvis
```

> **Note on Linux:** you may need to install the `portaudio` system package for `sounddevice`:
> - Ubuntu/Debian: `sudo apt install portaudio19-dev`
> - Fedora: `sudo dnf install portaudio-devel`
> - Arch: `sudo pacman -S portaudio`

## Troubleshooting

| Symptom | Fix |
|---|---|
| `pip install` fails on `llama-cpp-python` | Install CMake + a C/C++ compiler first; or use the `--no-llm` flag and point Jarvis at an external Ollama server |
| `sounddevice` raises `PortAudioError` | Install the portaudio system package (see note above) |
| Model download fails (checksum mismatch) | Delete `~/.jarvis/models/` and re-run `download_models.py` |
| GUI doesn't appear | Run `python -m jarvis --no-gui` to confirm TTS-only mode works, then check your display manager / Wayland config |
