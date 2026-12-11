# System Architecture

This page documents the high-level architecture of Jarvis. For component-level detail see the individual module pages under [Modules](modules/overview.md).

## Design Goals

1. **Fully offline.** No outbound network calls after initial model download. All inference (STT, LLM, TTS, NLU) runs on-device.
2. **Low latency target.** Wake-word → first TTS byte in under 2 s on a mid-range laptop (M1 / i5-12th gen, 16 GB RAM).
3. **Swappable components.** Every major subsystem sits behind an abstract base class so implementations can be replaced without touching callers.
4. **Auditability.** Every command execution is logged to a local SQLite audit table with timestamp, command, arguments, and result.

## Layered Pipeline

```
                    ┌────────────────────────────────────────────┐
                    │            User Interface Layer            │
                    │  dearpygui overlay · pystray tray · hotkey │
                    └──────────────────┬─────────────────────────┘
                                       │  user voice / keypress
                    ┌──────────────────▼─────────────────────────┐
                    │            Voice Capture Layer             │
                    │  openwakeword (wake-word) · silero-vad     │
                    │  sounddevice (audio I/O)                   │
                    └──────────────────┬─────────────────────────┘
                                       │  audio buffer
                    ┌──────────────────▼─────────────────────────┐
                    │              STT Layer                    │
                    │  faster-whisper (CTranslate2 backend)     │
                    │  → transcribed text + confidence          │
                    └──────────────────┬─────────────────────────┘
                                       │  text
                    ┌──────────────────▼─────────────────────────┐
                    │          NLU / Intent Layer                │
                    │  1. Rule-based regex patterns (fast path)  │
                    │  2. rapidfuzz fuzzy app-name matching      │
                    │  3. spaCy NER for entities                 │
                    │  4. LLM fallback for ambiguous commands    │
                    │  → ParsedIntent (action + entities)        │
                    └───────┬──────────────────┬───────────────┘
                            │                  │
              ┌─────────────▼──────┐  ┌────────▼────────────────┐
              │  Execution Engine  │  │   LLM / Conversational   │
              │  File ops · Shell │  │   llama.cpp · Ollama     │
              │  Web fetch · Plugins│  │   → free-form response  │
              └─────────────┬──────┘  └────────┬────────────────┘
                            │                  │
                    ┌───────▼──────────────────▼───────┐
                    │        Output / TTS Layer         │
                    │  Piper TTS (sentence-streaming)   │
                    │  GUI feedback · audit log (SQLite)│
                    └───────────────────────────────────┘
```

## Data Flow (Happy Path)

1. **Wake-word detected.** `openwakeword` flags the audio stream. VAD (`silero-vad`) waits for the end-of-utterance boundary.
2. **Transcription.** The audio buffer is passed to `faster-whisper`. The result is a transcribed string with per-token confidence.
3. **Intent parsing.** The parser first tries fast rule-based regex patterns. If no rule matches, it falls back to `rapidfuzz` fuzzy matching against a local app registry, then `spaCy` NER to extract named entities (files, URLs, commands). If the utterance is still ambiguous, a local LLM (`llama.cpp`) is queried for structured intent output.
4. **Execution.** The resolved `ParsedIntent` is dispatched to the Execution Engine. For file operations, shell commands, or web fetches the engine runs the action inside a subprocess sandbox. For conversational queries the LLM layer handles the response directly.
5. **Output.** The result text is fed into `PiperTTSEngine.synthesize_stream()`, which produces sentence-level PCM chunks and plays them via `sounddevice`. Simultaneously the result is rendered in the overlay GUI and the command is written to the SQLite audit log.

## Key Contracts (frozen interfaces)

The following abstract base classes define the frozen contracts between layers. No module may import across layers — communication happens only through these interfaces.

| Contract | Module | Location |
|---|---|---|
| `TTSEngine` | TTS | `src/jarvis/tts/base.py` |
| `IntentParser` | NLU | `src/jarvis/parser/base.py` |
| `ConfigLoader` | Core | `src/jarvis/core/config.py` |
| `Repository` (generic) | DB | `src/jarvis/db/repositories.py` |

The `IntentParser` and its supporting types (`IntentType`, `ParsedIntent`) will be defined in Milestone 1.

## Configuration

All runtime configuration lives in `~/.jarvis/config.yaml` (per-user, per-OS home directory). The config schema is defined in `src/jarvis/core/config.py` and validated on every load. Key sections:

| Section | Purpose |
|---|---|
| `voice` | Wake-word model, VAD threshold, STT language, sample rate |
| `nlu` | Fuzzy-match threshold, NER model, LLM fallback toggle |
| `tts` | Piper voice model path, sample rate, volume |
| `llm` | Model path, context length, temperature, max tokens |
| `security` | Blocked command patterns, sandbox level, audit log retention |
| `ui` | Overlay position, theme, tray icon behaviour |

The config is hot-reloaded with a 500 ms debounce (`save_config_debounced`).

## Database

SQLite (via Python's built-in `sqlite3`) is used for:

- **Audit log** — every executed command, timestamp, arguments, exit code.
- **Plugin registry** — metadata for installed plugins (name, version, intent patterns).
- **Settings overrides** — per-session or per-app preferences that layer on top of `config.yaml`.

The schema lives in `src/jarvis/db/schema.py`; the repository layer in `src/jarvis/db/repositories.py` isolates callers from raw SQL.

## Security Model

- **Command blocklist.** A configurable list of regex patterns (e.g., `rm -rf /`, `format C:`) is checked against every shell command before execution. Blocked commands are rejected and logged.
- **Subprocess sandboxing.** Shell commands run in a restricted environment: no network access, limited filesystem paths (user home + explicitly whitelisted directories), and a timeout (default 30 s).
- **Audit log.** Every execution (including rejected commands) is written to the `audit_log` table with an immutable timestamp.
- **No telemetry.** The application makes zero outbound network calls during operation. The only network use is the optional `requests` module for localhost HTTP to a locally-running llama.cpp / Ollama server.

## Plugin Architecture (planned)

Plugins are Python packages installed into `~/.jarvis/plugins/<name>/`. Each plugin exposes a `register()` function that returns a list of `IntentPattern` objects (name, regex, handler). The Execution Engine merges plugin patterns with built-in intents and resolves conflicts by specificity (longest-match wins). Plugins cannot access the LLM directly; they register intent handlers that receive a `ParsedIntent` and return a string response.
