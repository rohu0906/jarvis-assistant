# Intent Parser Module

**Location:** `src/jarvis/parser/`

The intent parser is the NLU layer that converts raw transcribed text into a structured `ParsedIntent` that the Execution Engine can act on.

## Files

| File | Purpose |
|---|---|
| `base.py` | `IntentType` enum, `ParsedIntent` dataclass, `IntentParser` ABC, and the `Rule` type. |
| `intent_parser.py` | `HybridIntentParser` — rule-based → rapidfuzz → spaCy NER → LLM fallback. |

## Frozen Contracts

```python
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
    source: str = "default"          # "regex" | "fuzzy" | "ner" | "llm" | "default" | "regex+fuzzy"

class IntentParser(ABC):
    def parse(self, transcript: str) -> ParsedIntent: ...
```

## Resolution Strategy

`HybridIntentParser` runs four stages cheapest-first and returns the first result that clears the confidence bar:

1. **Rule-based regex** — deterministic, pre-compiled patterns for high-frequency commands (system control, file search, app launch).
2. **rapidfuzz fuzzy matching** — resolves an app name against the local registry, tolerant to STT typos. Falls back to `difflib` if rapidfuzz is unavailable.
3. **spaCy NER** — extracts URLs and file entities to populate `entities`. Skipped when the model isn't installed.
4. **LLM fallback** — sends the transcript to a local LLM client that returns structured JSON; used for ambiguous free-form queries.

If no stage claims the transcript, the parser defaults to `LLM_QUERY` with confidence `0.3`.

## Optional Dependencies

`rapidfuzz`, `spaCy`, and the LLM client are all lazy/optional so the module imports and unit-tests cleanly without any of them. Each degrades gracefully:

- `rapidfuzz` missing → `difflib` fallback.
- `spaCy` model missing → NER stage skipped.
- No LLM client → fallback stage skipped.

## Public Helpers

```python
parser = HybridIntentParser(
    app_registry={"VS Code": ["vscode", "visual studio code", "code"]},
    fuzzy_threshold=80,
    llm_client=my_local_llm,       # optional
    nlp=spacy.load("en_core_web_sm"),  # optional
)
parser.register_app("Notepad", ["notepad", "notepad++"])
parser.add_rule(Rule(IntentType.PLUGIN, re.compile(r"^play\s+(?P<track>.+)$", re.I), {"track": "track"}))
```

## Unit Tests

`tests/unit/test_parser.py` — 29 tests covering every stage (regex, fuzzy, NER, LLM), edge cases (empty/whitespace transcripts, unresolvable apps, client exceptions), and the frozen contracts. All heavy deps are mocked or optional, so the suite runs in under a second with no model files.
