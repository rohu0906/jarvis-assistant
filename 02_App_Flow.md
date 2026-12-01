# Application Flow Diagram & Description
## Jarvis — Local Voice AI Assistant

**Version:** 1.0.0  
**Date:** 2026-10-05

---

## 1. High-Level Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        USER INTERFACE LAYER                      │
│   ┌──────────────┐   ┌──────────────┐   ┌─────────────────┐    │
│   │  System Tray │   │  GUI Overlay │   │  Settings Panel │    │
│   │    Icon      │   │  (Transcript)│   │  (config.yaml)  │    │
│   └──────┬───────┘   └──────┬───────┘   └────────┬────────┘    │
└──────────│──────────────────│────────────────────│─────────────┘
           │                  │                    │
           ▼                  ▼                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                      VOICE INTERFACE MODULE                      │
│   ┌──────────────────┐          ┌──────────────────────────┐   │
│   │  Audio Capture   │          │    Text-to-Speech (TTS)  │   │
│   │  (PyAudio/       │          │    (Coqui TTS / piper)   │   │
│   │   sounddevice)   │          │                          │   │
│   └────────┬─────────┘          └──────────────────────────┘   │
│            │                              ▲                      │
│            ▼                              │                      │
│   ┌──────────────────┐                   │                      │
│   │  Wake-Word Det.  │                   │                      │
│   │  (OpenWakeWord / │                   │  Synthesized Audio   │
│   │   Porcupine-free)│                   │                      │
│   └────────┬─────────┘                   │                      │
│            │ triggered                   │                      │
│            ▼                             │                      │
│   ┌──────────────────┐                   │                      │
│   │  Speech-to-Text  │                   │                      │
│   │  (Whisper.cpp /  │                   │                      │
│   │   Vosk offline)  │                   │                      │
│   └────────┬─────────┘                   │                      │
└────────────│────────────────────────────│────────────────────-─┘
             │ raw transcript              │ final response text
             ▼                             │
┌─────────────────────────────────────────────────────────────────┐
│                     COMMAND PARSER MODULE                        │
│   ┌──────────────────────────────────────────────────────────┐  │
│   │   Intent Classifier (spaCy / sentence-transformers       │  │
│   │   + rule-based patterns)                                 │  │
│   └────────────────────┬─────────────────────────────────────┘  │
│                        │                                         │
│         ┌──────────────┼──────────────────┐                     │
│         ▼              ▼                  ▼                      │
│   ┌──────────┐  ┌───────────┐  ┌──────────────────┐            │
│   │  System  │  │  File /   │  │  Open-Ended LLM  │            │
│   │ Command  │  │  App Cmd  │  │  Query (fallback) │            │
│   └────┬─────┘  └─────┬─────┘  └────────┬─────────┘            │
└────────│──────────────│─────────────────│────────────────────-─┘
         │              │                 │
         ▼              ▼                 ▼
┌────────────────────────────────────────────────────────────────┐
│               EXECUTION ENGINE MODULE                           │
│   ┌────────────────┐  ┌──────────────┐  ┌───────────────────┐  │
│   │ System Control │  │  File Search │  │  Local LLM        │  │
│   │ (volume,       │  │  (ripgrep /  │  │  (llama.cpp with  │  │
│   │  brightness,   │  │   os.walk)   │  │   GGUF model)     │  │
│   │  app launch)   │  │              │  │                   │  │
│   └────────┬───────┘  └──────┬───────┘  └────────┬──────────┘  │
│            │                 │                    │             │
│            └────────┬────────┘                    │             │
│                     ▼                             │             │
│          ┌────────────────────┐                   │             │
│          │  Security Sandbox  │                   │             │
│          │  (subprocess +     │                   │             │
│          │   blocklist check) │                   │             │
│          └────────┬───────────┘                   │             │
└───────────────────│───────────────────────────────│────────────┘
                    │                               │
                    ▼                               ▼
┌────────────────────────────────────────────────────────────────┐
│                  PERSISTENCE LAYER                              │
│   ┌───────────────────┐        ┌──────────────────────────┐   │
│   │   SQLite DB        │        │   config.yaml            │   │
│   │  (command_history, │        │   (~/.jarvis/config.yaml)│   │
│   │   audit_log,       │        │                          │   │
│   │   plugin_state)    │        │                          │   │
│   └───────────────────┘        └──────────────────────────┘   │
└────────────────────────────────────────────────────────────────┘
```

---

## 2. Detailed Flow: Voice Command Lifecycle

### Step 1 — Idle / Wake Detection

```
[System Tray: Idle (grey icon)]
         │
         ▼
Audio stream is active at low-power level
         │
         ├─── Wake-word detected ("Hey Jarvis") ────────────────────┐
         │                                                           │
         └─── Hotkey pressed (default: Ctrl+Ctrl) ──────────────────┤
                                                                     │
                                                                     ▼
                                                         [Tray: Listening (blue)]
```

### Step 2 — Audio Capture & STT

```
[Listening state]
         │
         ▼
PyAudio/sounddevice captures 16 kHz mono PCM frames
         │
         ▼
Voice Activity Detection (WebRTC VAD or Silero VAD)
detects end-of-utterance (250 ms silence threshold)
         │
         ▼
Audio buffer passed to Whisper.cpp (or Vosk fallback)
         │
         ▼
Raw transcript text returned                [Tray: Processing (yellow)]
```

### Step 3 — Intent Classification & Entity Extraction

```
Raw transcript: "Open Visual Studio Code and search for config files"
         │
         ▼
Preprocessing: lowercase, strip punctuation
         │
         ▼
Rule-based pattern matching (regex / keyword spotting)
         │
    ┌────┴──────────────────────────────────────────────┐
    │ Match found                                       │ No match
    ▼                                                   ▼
Intent: OPEN_APP + SEARCH_FILES               Intent: LLM_QUERY
Entity: app="Visual Studio Code"              (full transcript sent to LLM)
Entity: query="config files"
```

### Step 4a — Execution: System / File Commands

```
Intent + Entities
         │
         ▼
Security check:
  - Is command in blocklist?  → Reject, respond "I can't do that."
  - Does path traversal exist?→ Sanitize path
  - Is app on allowlist?      → Execute / prompt user
         │
         ▼
subprocess.Popen (or platform API call)
         │
         ├── Windows: ShellExecute via ctypes / winreg lookup
         ├── macOS:   subprocess ["open", "-a", <app>]
         └── Linux:   xdg-open or dbus-send
         │
         ▼
Result string → Response Generator → TTS → Audio output
         │
         ▼
Log to SQLite: {timestamp, intent, entities, result, duration_ms}
```

### Step 4b — Execution: Local LLM Query

```
Transcript text
         │
         ▼
Prepend system prompt from config + last N turns from SQLite context
         │
         ▼
Send prompt to llama.cpp server (local HTTP on 127.0.0.1:8080)
         │
         ▼
Stream tokens back via SSE (Server-Sent Events)
         │
         ▼
Sentence detector: flush complete sentences to TTS as they arrive
(reduces perceived latency)
         │
         ▼
Full response assembled → stored in SQLite conversation_history
         │
         ▼
Audio playback complete     [Tray: Idle (grey)]
```

---

## 3. Plugin Extension Flow

```
Plugin drops a Python file into ~/.jarvis/plugins/
         │
         ▼
Plugin Loader (on startup) scans directory
         │
         ▼
Each plugin must implement PluginBase interface:
  - name: str
  - intent_patterns: List[str]   (regex patterns to match)
  - handle(intent, entities) -> str
         │
         ▼
Plugin's intent_patterns are registered with the Command Parser
         │
         ▼
Matching commands routed to plugin.handle()
         │
         ▼
Result flows back into normal TTS → audio pipeline
```

---

## 4. State Machine

```
States:       IDLE → LISTENING → TRANSCRIBING → PARSING → EXECUTING → SPEAKING → IDLE
                  ↑                                                              │
                  └──────────────────── (loop) ────────────────────────────────┘

Error states: Any state → ERROR → log error → IDLE
Wake-word cancellation: LISTENING → (silence timeout 8s) → IDLE
```

---

## 5. Data Flow Summary Table

| From Module | To Module | Data Type | Transport |
|---|---|---|---|
| Audio Capture | STT Engine | PCM audio buffer (bytes) | In-process queue |
| STT Engine | Command Parser | Transcript string (UTF-8) | In-process function call |
| Command Parser | Execution Engine | Intent + Entities (dict) | In-process function call |
| Execution Engine | Local LLM | Prompt string | HTTP/localhost:8080 |
| Local LLM | TTS Engine | Token stream (string chunks) | SSE / in-process generator |
| TTS Engine | Audio Output | WAV audio buffer | PyAudio stream |
| Execution Engine | SQLite | Audit log record (dict) | SQLite3 Python binding |
| Settings Panel | config.yaml | YAML key-value pairs | File I/O |

---

## Key Takeaways

- The flow is a linear pipeline: Audio → STT → Parser → Execution → TTS → Audio.
- Wake-word detection runs continuously at low power; full STT only activates on trigger.
- Security sandboxing occurs at the Execution Engine boundary before any OS call.
- LLM queries use sentence-streaming to TTS to minimize perceptible response latency.
- Plugins integrate cleanly at the Parser level without touching the core pipeline.
- All inter-module data stays in-process or on localhost; nothing reaches the network.
