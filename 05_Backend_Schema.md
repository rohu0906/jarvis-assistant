# Back-End Database & API Schema
## Jarvis — Local Data Layer & Internal API Contracts

**Version:** 1.0.0  
**Date:** 2026-10-05

---

## 1. Overview

Jarvis uses two persistence mechanisms:

1. **SQLite** (`~/.jarvis/jarvis.db`) — structured data: command history, audit logs, conversation context, plugin state.
2. **YAML** (`~/.jarvis/config.yaml`) — user preferences and system configuration.

All data stays on the local machine. The SQLite file is owned by the running user and has `600` permissions (read/write owner only) set on creation. There are no network databases, ORMs that phone home, or telemetry hooks.

---

## 2. SQLite Schema

### 2.1 Database Initialization

```python
# src/db/schema.py
import sqlite3
import os
from pathlib import Path

DB_PATH = Path.home() / ".jarvis" / "jarvis.db"

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS commands (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT    NOT NULL,
    transcript      TEXT    NOT NULL,
    intent          TEXT    NOT NULL,        -- e.g. OPEN_APP, SEARCH_FILES, LLM_QUERY
    entities        TEXT,                    -- JSON-encoded dict of extracted entities
    handler         TEXT    NOT NULL,        -- module that handled it
    result_summary  TEXT,                    -- short human-readable outcome
    success         INTEGER NOT NULL DEFAULT 1,  -- 1=success, 0=failure
    duration_ms     INTEGER,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    command_id      INTEGER REFERENCES commands(id) ON DELETE SET NULL,
    action          TEXT    NOT NULL,        -- e.g. SUBPROCESS_EXEC, FILE_READ, APP_LAUNCH
    detail          TEXT,                    -- sanitized detail (no credentials)
    risk_level      TEXT    NOT NULL DEFAULT 'LOW',  -- LOW, MEDIUM, HIGH
    blocked         INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS conversation_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT    NOT NULL,
    role            TEXT    NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
    content         TEXT    NOT NULL,
    token_count     INTEGER,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS plugin_state (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    plugin_name     TEXT    NOT NULL,
    key             TEXT    NOT NULL,
    value           TEXT,                    -- JSON-encoded value
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(plugin_name, key)
);

CREATE TABLE IF NOT EXISTS model_registry (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    model_type      TEXT    NOT NULL,        -- STT, TTS, LLM, WAKE_WORD
    model_name      TEXT    NOT NULL,
    file_path       TEXT    NOT NULL,
    sha256          TEXT    NOT NULL,
    size_bytes      INTEGER,
    downloaded_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    is_active       INTEGER NOT NULL DEFAULT 1
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_commands_session    ON commands(session_id);
CREATE INDEX IF NOT EXISTS idx_commands_intent     ON commands(intent);
CREATE INDEX IF NOT EXISTS idx_commands_created    ON commands(created_at);
CREATE INDEX IF NOT EXISTS idx_convo_session       ON conversation_history(session_id, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_command       ON audit_log(command_id);
CREATE INDEX IF NOT EXISTS idx_plugin_state_name   ON plugin_state(plugin_name);
"""

def init_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    conn.execute("INSERT OR IGNORE INTO schema_version(version) VALUES (1)")
    conn.commit()
    # Lock down file permissions on POSIX systems
    if os.name != "nt":
        os.chmod(DB_PATH, 0o600)
    return conn
```

### 2.2 Table Reference

#### `commands`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-incremented row ID |
| `session_id` | TEXT | UUID generated per application run |
| `transcript` | TEXT | Raw STT output |
| `intent` | TEXT | Classified intent label |
| `entities` | TEXT (JSON) | e.g. `{"app": "VS Code", "query": "config"}` |
| `handler` | TEXT | Python module path that executed the command |
| `result_summary` | TEXT | Human-readable outcome string |
| `success` | INTEGER | 1 = success, 0 = failure |
| `duration_ms` | INTEGER | End-to-end processing time |
| `created_at` | TEXT | ISO 8601 UTC timestamp |

#### `audit_log`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-incremented row ID |
| `command_id` | INTEGER FK | References `commands.id` |
| `action` | TEXT | OS action taken (e.g. `APP_LAUNCH`, `FILE_READ`) |
| `detail` | TEXT | Sanitized detail — never includes credentials or passwords |
| `risk_level` | TEXT | `LOW` / `MEDIUM` / `HIGH` |
| `blocked` | INTEGER | 1 if blocked by security layer |
| `created_at` | TEXT | ISO 8601 UTC timestamp |

#### `conversation_history`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-incremented row ID |
| `session_id` | TEXT | Matches `commands.session_id` |
| `role` | TEXT | `user`, `assistant`, or `system` |
| `content` | TEXT | Message text |
| `token_count` | INTEGER | Estimated token count for context window management |
| `created_at` | TEXT | ISO 8601 UTC timestamp |

#### `plugin_state`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-incremented row ID |
| `plugin_name` | TEXT | Plugin identifier (e.g. `calendar_plugin`) |
| `key` | TEXT | State key (e.g. `last_sync`, `default_calendar`) |
| `value` | TEXT (JSON) | Arbitrary JSON-encoded value |
| `updated_at` | TEXT | ISO 8601 UTC timestamp |

#### `model_registry`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-incremented row ID |
| `model_type` | TEXT | `STT`, `TTS`, `LLM`, `WAKE_WORD` |
| `model_name` | TEXT | Human-readable model name |
| `file_path` | TEXT | Absolute path to model file |
| `sha256` | TEXT | SHA-256 checksum for integrity verification |
| `size_bytes` | INTEGER | Model file size |
| `downloaded_at` | TEXT | ISO 8601 UTC timestamp |
| `is_active` | INTEGER | 1 = currently active model for its type |

---

## 3. Data Access Layer (Repository Pattern)

All database interactions go through typed repository classes. No raw SQL outside `src/db/`.

```python
# src/db/repositories.py
from __future__ import annotations
import json, sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

@dataclass
class CommandRecord:
    id: int
    session_id: str
    transcript: str
    intent: str
    entities: dict
    handler: str
    result_summary: str
    success: bool
    duration_ms: int
    created_at: str

class CommandRepository:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def insert(
        self,
        session_id: str,
        transcript: str,
        intent: str,
        entities: dict,
        handler: str,
        result_summary: str,
        success: bool,
        duration_ms: int,
    ) -> int:
        cur = self._conn.execute(
            """INSERT INTO commands
               (session_id, transcript, intent, entities, handler,
                result_summary, success, duration_ms)
               VALUES (?,?,?,?,?,?,?,?)""",
            (session_id, transcript, intent, json.dumps(entities),
             handler, result_summary, int(success), duration_ms),
        )
        self._conn.commit()
        return cur.lastrowid

    def recent(self, session_id: str, limit: int = 10) -> list[CommandRecord]:
        rows = self._conn.execute(
            """SELECT * FROM commands WHERE session_id=?
               ORDER BY created_at DESC LIMIT ?""",
            (session_id, limit),
        ).fetchall()
        return [
            CommandRecord(**{**dict(r), "entities": json.loads(r["entities"] or "{}")})
            for r in rows
        ]


class ConversationRepository:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def append(self, session_id: str, role: str, content: str,
               token_count: int = 0) -> None:
        self._conn.execute(
            """INSERT INTO conversation_history
               (session_id, role, content, token_count) VALUES (?,?,?,?)""",
            (session_id, role, content, token_count),
        )
        self._conn.commit()

    def get_context(self, session_id: str, max_turns: int = 10) -> list[dict]:
        """Return the last N turns as a list of {role, content} dicts for the LLM."""
        rows = self._conn.execute(
            """SELECT role, content FROM conversation_history
               WHERE session_id=? ORDER BY created_at DESC LIMIT ?""",
            (session_id, max_turns * 2),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def prune_old_sessions(self, keep_days: int = 30) -> int:
        """Delete conversation history older than keep_days. Returns rows deleted."""
        cur = self._conn.execute(
            "DELETE FROM conversation_history WHERE created_at < datetime('now', ?)",
            (f"-{keep_days} days",),
        )
        self._conn.commit()
        return cur.rowcount
```

---

## 4. Configuration Schema (config.yaml)

```yaml
# ~/.jarvis/config.yaml
# Auto-generated on first run. Edit manually or via Settings panel.

version: 1

voice:
  wake_word: "hey jarvis"
  wake_word_sensitivity: 0.5        # 0.0 (permissive) – 1.0 (strict)
  hotkey: "ctrl+ctrl"               # double-tap Ctrl
  language: "en"                    # BCP-47 language code
  silence_threshold_ms: 250         # milliseconds of silence = end-of-utterance
  max_recording_seconds: 30

stt:
  engine: "faster-whisper"          # faster-whisper | vosk
  model: "small"                    # tiny | base | small | medium (Whisper sizes)
  device: "cpu"                     # cpu | cuda | mps
  compute_type: "int8"              # int8 | float16 | float32

tts:
  engine: "piper"                   # piper | coqui
  voice_model: "en_US-lessac-medium.onnx"
  speed: 1.0                        # 0.5 – 2.0
  pitch: 1.0                        # 0.5 – 2.0
  volume: 0.85

llm:
  enabled: true
  engine: "llama-cpp"
  model_path: "~/.jarvis/models/phi-3-mini-q4_k_m.gguf"
  context_length: 2048
  max_tokens: 512
  temperature: 0.7
  top_p: 0.95
  server_port: 8080                 # localhost only; never exposed externally
  n_threads: 4                      # CPU thread count for llama.cpp

security:
  command_blocklist:
    - "rm -rf"
    - "format "
    - "del /s /q"
    - "DROP TABLE"
    - "shutdown -h now"
    - ":(){ :|:& };:"               # fork bomb pattern
  allow_shell_scripts: false        # must be explicitly enabled by user
  plugin_allowlist: []              # empty = no plugins allowed; add plugin names to enable

ui:
  overlay_position: "bottom-right"  # top-left | top-right | bottom-left | bottom-right
  overlay_opacity: 0.92
  theme: "dark"
  font_size: 14
  show_transcript: true
  show_response: true
  startup_notification: true

system:
  start_on_login: false
  db_path: "~/.jarvis/jarvis.db"
  log_level: "INFO"                 # DEBUG | INFO | WARNING | ERROR
  conversation_history_days: 30
  session_id_prefix: "jarvis"
```

---

## 5. Internal API Contracts

Each module exposes a well-defined Python interface. Modules communicate via direct function calls (same process) or `127.0.0.1` HTTP (for the llama.cpp subprocess).

### 5.1 STT Engine Interface

```python
# src/stt/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass

@dataclass
class TranscriptResult:
    text: str
    confidence: float       # 0.0 – 1.0
    language: str
    duration_ms: int

class STTEngine(ABC):
    @abstractmethod
    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult:
        """Transcribe raw PCM audio bytes. Blocking call."""
        ...

    @abstractmethod
    def transcribe_stream(self, audio_stream) -> TranscriptResult:
        """Transcribe from a real-time audio generator (for streaming STT)."""
        ...
```

### 5.2 TTS Engine Interface

```python
# src/tts/base.py
from abc import ABC, abstractmethod
from typing import Generator

class TTSEngine(ABC):
    @abstractmethod
    def synthesize(self, text: str) -> bytes:
        """Return WAV audio bytes for the given text. Blocking."""
        ...

    @abstractmethod
    def synthesize_stream(self, text: str) -> Generator[bytes, None, None]:
        """Yield WAV chunks progressively for sentence-streaming."""
        ...

    @abstractmethod
    def speak(self, text: str) -> None:
        """Synthesize and play audio to the default output device."""
        ...
```

### 5.3 Intent Parser Interface

```python
# src/parser/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

class IntentType(str, Enum):
    OPEN_APP      = "OPEN_APP"
    SEARCH_FILES  = "SEARCH_FILES"
    SYSTEM_CTRL   = "SYSTEM_CTRL"
    LLM_QUERY     = "LLM_QUERY"
    PLUGIN        = "PLUGIN"
    UNKNOWN       = "UNKNOWN"

@dataclass
class ParsedIntent:
    intent: IntentType
    entities: dict = field(default_factory=dict)
    raw_text: str = ""
    confidence: float = 1.0
    plugin_name: str | None = None   # set when intent == PLUGIN

class IntentParser(ABC):
    @abstractmethod
    def parse(self, transcript: str) -> ParsedIntent:
        ...
```

### 5.4 Execution Engine Interface

```python
# src/execution/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from jarvis.parser.base import ParsedIntent

@dataclass
class ExecutionResult:
    success: bool
    response_text: str          # what Jarvis should say
    detail: str = ""            # technical detail for audit log
    duration_ms: int = 0

class CommandExecutor(ABC):
    @abstractmethod
    def can_handle(self, intent: ParsedIntent) -> bool:
        ...

    @abstractmethod
    def execute(self, intent: ParsedIntent) -> ExecutionResult:
        ...
```

### 5.5 Plugin Interface

```python
# src/plugins/base.py
from abc import ABC, abstractmethod
from jarvis.parser.base import ParsedIntent
from jarvis.execution.base import ExecutionResult
import sqlite3

class PluginBase(ABC):
    name: str                           # unique plugin identifier
    version: str
    intent_patterns: list[str]          # regex patterns to match transcripts

    def __init__(self, db_conn: sqlite3.Connection, config: dict):
        self.db = db_conn
        self.config = config

    @abstractmethod
    def handle(self, intent: ParsedIntent) -> ExecutionResult:
        ...

    def get_state(self, key: str):
        row = self.db.execute(
            "SELECT value FROM plugin_state WHERE plugin_name=? AND key=?",
            (self.name, key)
        ).fetchone()
        import json
        return json.loads(row["value"]) if row else None

    def set_state(self, key: str, value) -> None:
        import json
        self.db.execute(
            """INSERT INTO plugin_state (plugin_name, key, value, updated_at)
               VALUES (?,?,?,datetime('now'))
               ON CONFLICT(plugin_name,key) DO UPDATE SET value=excluded.value,
               updated_at=excluded.updated_at""",
            (self.name, key, json.dumps(value))
        )
        self.db.commit()
```

### 5.6 LLM Server API (llama.cpp HTTP)

llama.cpp is launched as a subprocess on `127.0.0.1:8080`. The internal API follows the llama.cpp server's native OpenAI-compatible endpoint.

**Endpoint:** `POST http://127.0.0.1:8080/v1/chat/completions`

```json
// Request body
{
  "model": "phi-3-mini",
  "messages": [
    {"role": "system", "content": "You are Jarvis, a helpful local AI assistant."},
    {"role": "user",   "content": "What is the capital of France?"}
  ],
  "max_tokens": 512,
  "temperature": 0.7,
  "stream": true
}

// Streaming response (SSE)
data: {"choices":[{"delta":{"content":"The "},"finish_reason":null}]}
data: {"choices":[{"delta":{"content":"capital "},"finish_reason":null}]}
data: {"choices":[{"delta":{"content":"of France is Paris."},"finish_reason":"stop"}]}
data: [DONE]
```

The LLM manager starts and monitors the llama.cpp subprocess:

```python
# src/llm/manager.py
import subprocess, requests, time, signal
from pathlib import Path

class LLMManager:
    def __init__(self, config: dict):
        self.cfg = config["llm"]
        self._process: subprocess.Popen | None = None
        self.base_url = f"http://127.0.0.1:{self.cfg['server_port']}"

    def start(self) -> None:
        model_path = Path(self.cfg["model_path"]).expanduser()
        cmd = [
            "llama-server",        # installed by llama-cpp-python
            "--model", str(model_path),
            "--ctx-size", str(self.cfg["context_length"]),
            "--threads", str(self.cfg["n_threads"]),
            "--host", "127.0.0.1",
            "--port", str(self.cfg["server_port"]),
            "--no-mmap",
        ]
        self._process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._wait_ready(timeout=30)

    def _wait_ready(self, timeout: int) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                r = requests.get(f"{self.base_url}/health", timeout=1)
                if r.status_code == 200:
                    return
            except requests.ConnectionError:
                time.sleep(0.5)
        raise TimeoutError("llama.cpp server did not start in time")

    def chat(self, messages: list[dict], stream: bool = True):
        payload = {
            "model": "local",
            "messages": messages,
            "max_tokens": self.cfg["max_tokens"],
            "temperature": self.cfg["temperature"],
            "stream": stream,
        }
        return requests.post(
            f"{self.base_url}/v1/chat/completions",
            json=payload,
            stream=stream,
            timeout=60,
        )

    def stop(self) -> None:
        if self._process:
            self._process.send_signal(signal.SIGTERM)
            self._process.wait(timeout=5)
```

---

## 6. Security Layer

```python
# src/security/sandbox.py
import re, shlex
from jarvis.parser.base import ParsedIntent, IntentType

BLOCKLIST_PATTERNS: list[str] = []   # loaded from config at startup

def check_intent(intent: ParsedIntent, config: dict) -> tuple[bool, str]:
    """
    Returns (is_safe: bool, reason: str).
    Call this before any execution step.
    """
    patterns = config.get("security", {}).get("command_blocklist", [])
    combined_text = (intent.raw_text + " " +
                     " ".join(str(v) for v in intent.entities.values())).lower()

    for pattern in patterns:
        if re.search(re.escape(pattern.lower()), combined_text):
            return False, f"Blocked: matches security pattern '{pattern}'"

    # Shell scripts require explicit user opt-in
    if not config["security"].get("allow_shell_scripts", False):
        if intent.intent == IntentType.SYSTEM_CTRL:
            if "script" in intent.entities or "shell" in intent.entities:
                return False, "Shell script execution is disabled. Enable in Settings → Security."

    return True, "OK"
```

---

## Key Takeaways

- SQLite with WAL mode and a repository pattern provides thread-safe, file-based persistence with zero external dependencies.
- The `config.yaml` schema is versioned; future schema migrations can be handled via the `schema_version` table.
- All inter-module boundaries are defined as abstract base classes — concrete implementations are swappable (e.g., swap Whisper for Vosk) without changing calling code.
- The LLM runs as a subprocess on `127.0.0.1` only, inaccessible from other machines or processes.
- The security layer runs as a gate at the Execution Engine boundary; every execution must pass `check_intent()` before any OS call.
- Plugin state is namespaced in SQLite, preventing plugin-to-plugin data collisions.
