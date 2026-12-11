# Jarvis

**Jarvis** is a 100% offline, privacy-first desktop voice AI assistant for Windows, macOS, and Linux. No cloud calls, no telemetry, no subscription — every component (STT, LLM, TTS, NLU) runs on your machine.

## Key Principles

- **Privacy-first** — zero outbound network calls during operation; all audio and text stay on-device.
- **Zero cost** — every library and tool is free and open-source (MIT, Apache-2.0, BSD, MPL-2.0).
- **Modular** — each subsystem (voice capture, STT, intent parsing, execution, LLM, TTS) sits behind an abstract interface and can be swapped independently.
- **Extensible** — third-party plugins drop into `~/.jarvis/plugins/` and register new intent patterns without touching core code.
- **Secure** — command blocklist, subprocess sandboxing, and an audit log on every execution.

## Architecture at a Glance

```
┌─────────────────────────────────────────────────────────────────┐
│                        User Interface                           │
│   (dearpygui overlay · pystray tray · keyboard shortcuts)       │
└──────────────────────────────┬──────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────┐
│                     Voice Pipeline                               │
│   Wake-word → VAD → STT (faster-whisper) → text                 │
└──────────────────────────────┬──────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────┐
│                  NLU / Intent Layer                             │
│   Rule-based patterns · rapidfuzz · spaCy NER · LLM fallback   │
└──────────┬───────────────────────────────────┬──────────────────┘
           │                                   │
           ▼                                   ▼
┌──────────────────────────┐     ┌───────────────────────────────┐
│     Execution Engine     │     │   LLM (llama.cpp / Ollama)   │
│  File ops · Shell · Web  │     │  Conversational Q&A · Reasoning│
└──────────────────────────┘     └───────────────────────────────┘
           │                                   │
           └───────────────┬───────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                      TTS / Output                              │
│   Piper TTS (streaming) · GUI feedback · audit log (SQLite)    │
└─────────────────────────────────────────────────────────────────┘
```

## Quick Start

```bash
# 1. Clone and enter the repo
git clone https://github.com/your-org/jarvis.git
cd jarvis

# 2. Create a virtual environment
python -m venv .venv
source .venv/bin/activate      # Linux / macOS
.venv\Scripts\activate          # Windows (Git Bash)

# 3. Install with voice + LLM extras
pip install -e ".[voice,llm,dev]"

# 4. Download models (one-time)
python scripts/download_models.py --preset standard

# 5. Run
python -m jarvis               # with GUI
python -m jarvis --no-gui      # headless / TTS-only
```

## Documentation Map

| Topic | Page |
|---|---|
| System architecture & data flow | [Architecture](architecture.md) |
| Installing on your OS | [Installation](getting-started/installation.md) |
| First launch walkthrough | [First Run](getting-started/first-run.md) |
| Module reference (config, TTS, DB, parser) | [Modules Overview](modules/overview.md) |
| Contributing & code style | [Contribution Guide](development/contributing.md) |

## Project Status

Jarvis is in **active development** (v0.1.0-alpha). The table below tracks the milestone plan:

| Milestone | Scope | Status |
|---|---|---|
| M0 — Project skeleton | Repo layout, config, DB, TTS, install scripts, docs | In progress |
| M1 — NLU core | Intent parser, entity extraction, LLM fallback | Pending |
| M2 — Execution engine | File ops, shell commands, web fetch, plugin host | Pending |
| M3 — Voice pipeline | Wake-word, VAD, streaming STT integration | Pending |
| M4 — GUI / Tray | Overlay window, system tray, settings panel | Pending |
| M5 — Packaging | Installers, auto-update, release CI | Pending |

## License

Apache-2.0 — see [LICENSE](https://github.com/your-org/jarvis/blob/main/LICENSE).
