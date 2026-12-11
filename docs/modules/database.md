# Database Module

**Location:** `src/jarvis/db/`

The database module provides a thin, typed wrapper around SQLite for Jarvis's local persistence needs: audit logging, plugin metadata, and per-session settings overrides.

## Files

| File | Purpose |
|---|---|
| `schema.py` | DDL statements for all tables. `SCHEMA_VERSION = 1`. |
| `repositories.py` | Generic `Repository[T]` base class and concrete repositories. |

## Schema

### `audit_log`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER PK | Auto-increment |
| `timestamp` | TEXT (ISO-8601) | UTC, e.g. `2026-12-07T09:30:00Z` |
| `command` | TEXT | The resolved intent or shell command string |
| `arguments` | TEXT (JSON) | Serialized argument dict, nullable |
| `result_code` | INTEGER | 0 = success, non-zero = failure |
| `result_message` | TEXT | Human-readable result or error message |
| `rejected` | BOOLEAN | `1` if the command was blocked by the security layer |

### `plugin_registry`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER PK | |
| `name` | TEXT UNIQUE | Plugin package name |
| `version` | TEXT | Semantic version |
| `intents` | TEXT (JSON) | List of registered intent pattern names |
| `installed_at` | TEXT (ISO-8601) | |

### `settings_overrides`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER PK | |
| `scope` | TEXT | `"global"`, `"app"`, `"session"` |
| `key` | TEXT | Dotted config key, e.g. `voice.vad_threshold` |
| `value` | TEXT (JSON) | Serialized value |
| `updated_at` | TEXT (ISO-8601) | |

## Repository API

```python
class Repository(Generic[T]):
    def insert(self, record: T) -> int: ...
    def update(self, record: T) -> None: ...
    def delete(self, pk: int) -> None: ...
    def find_by_id(self, pk: int) -> T | None: ...
    def all(self) -> list[T]: ...
    def query(self, sql: str, params: tuple = ()) -> list[T]: ...

class AuditLogRepository(Repository[AuditEntry]):
    def log(self, entry: AuditEntry) -> None: ...
    def recent(self, limit: int = 50) -> list[AuditEntry]: ...
```

## Unit Tests

`tests/unit/test_db.py` — 5 tests covering schema creation, insert/select round-trip, and audit log querying. All tests use an in-memory SQLite database (no file I/O).
