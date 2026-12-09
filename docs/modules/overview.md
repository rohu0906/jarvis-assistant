# Modules Overview

Jarvis is organised into small, single-responsibility modules under `src/jarvis/`. Each module exposes a frozen abstract interface so callers never depend on a concrete implementation.

## Module Map

```
src/jarvis/
├── core/
│   ├── __init__.py
│   └── config.py          # ConfigLoader, DEFAULT_CONFIG, save_config, validate_config
├── db/
│   ├── __init__.py
│   ├── schema.py          # DDL for audit_log, plugin_registry, settings_overrides
│   └── repositories.py    # Generic Repository[T], AuditLogRepository, etc.
├── tts/
│   ├── __init__.py
│   ├── base.py            # TTSEngine ABC
│   └── piper_engine.py    # PiperTTSEngine (lazy-load, sentence streaming, playback)
├── parser/                # (Milestone 1)
│   ├── __init__.py
│   ├── base.py            # IntentType, ParsedIntent, IntentParser ABC
│   └── intent_parser.py  # Hybrid: regex → rapidfuzz → spaCy NER → LLM fallback
└── main.py                # Entry point: python -m jarvis
```

## Inter-module Dependencies

```
main.py
  ├── core.config        (load user config)
  ├── db.repositories    (audit log, settings overrides)
  ├── tts.piper_engine   (TTS output)
  └── parser.intent_parser  (intent resolution)
       └── LLM (llama.cpp)  (fallback only, called via requests to localhost)
```

No module imports from another module's internals. All cross-module calls go through the public abstract interfaces defined in `base.py` or `__init__.py`.

## Module Reference Pages

- [Config](config.md)
- [TTS](tts.md)
- [Database](database.md)
- [Intent Parser](parser.md)
