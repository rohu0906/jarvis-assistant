# Config Module

**Location:** `src/jarvis/core/config.py`

The config module handles loading, saving, and validating the Jarvis user configuration file at `~/.jarvis/config.yaml`.

## Public API

| Symbol | Description |
|---|---|
| `DEFAULT_CONFIG: dict` | The complete default config dictionary, used as the baseline for validation and for writing new config files. |
| `load_config(path: str \| None) -> dict` | Loads and validates config from `path` (or `~/.jarvis/config.yaml` if `None`). Merges missing keys with `DEFAULT_CONFIG`. |
| `save_config(config: dict, path: str \| None) -> None` | Atomically writes `config` to disk (write-to-temp + rename). |
| `save_config_debounced(config: dict, path: str \| None, delay_ms: int = 500) -> None` | Schedules a debounced save. Rapid successive calls collapse into a single write after `delay_ms` of inactivity. |
| `validate_config(config: dict) -> list[str]` | Returns a list of validation error strings (empty list = valid). |

## Config Sections

```yaml
voice:
  wakeword: "hey_jarvis"
  stt_language: "en"
  sample_rate: 16000
  vad_threshold: 0.5

nlu:
  fuzzy_threshold: 85
  ner_model: "en_core_web_sm"
  llm_fallback: true

tts:
  model_path: "~/.jarvis/models/piper/en_US-lessac-medium.onnx"
  sample_rate: 22050
  volume: 0.8

llm:
  model_path: "~/.jarvis/models/llama/ggml-model-q4_k_m.gguf"
  context_length: 2048
  temperature: 0.7
  max_tokens: 512

security:
  blocked_patterns:
    - "rm -rf /"
    - "format C:"
  sandbox_timeout_s: 30
  audit_retention_days: 90

ui:
  overlay_position: "top-right"
  theme: "dark"
  tray_visible: true
```

## Validation Rules

- All required sections must be present (missing sections are filled from `DEFAULT_CONFIG`).
- `sample_rate` must be one of {8000, 16000, 22050, 44100, 48000}.
- `fuzzy_threshold` must be an int in [0, 100].
- `temperature` must be a float in [0.0, 2.0].
- `blocked_patterns` must be a list of strings.

## Unit Tests

`tests/unit/test_config.py` — 15 tests covering default merge, round-trip save/load, debounce coalescing, and validation error reporting.
