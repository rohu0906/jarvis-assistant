"""
File-search subsystem.

Finds files whose path matches a spoken query, so Jarvis can "find X".

Design notes:
- The parser emits ``SEARCH_FILES`` with either ``entities["query"]`` (from
  the regex rule) or ``entities["file"]``/``entities["url"]`` (from spaCy NER).
  This handler prefers ``query``, falling back to ``file``.
- Search roots and result cap are injected so the handler is testable and so
  each user can scope the search to their own directories (privacy first).
- The walk is an injected callable returning an iterator of file paths, so the
  unit tests never touch the real filesystem and never depend on the platform.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from jarvis.parser.base import IntentType, ParsedIntent

from .base import CommandExecutor, ExecutionResult

# Default scope: the user's home. Kept conservative -- a full-disk walk is
# slow and the search results feed straight into what Jarvis says out loud.
_DEFAULT_ROOTS: tuple[Path, ...] = (Path.home(),)

# Directories too expensive to walk on every search.
_SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".mypy_cache"}


def _default_walk(root: Path) -> Iterator[Path]:
    """Walk *root* yielding file paths, skipping hidden and heavy directories."""
    for dirpath, dirnames, filenames in os.walk(root):
        # Prune expensive/hidden directories in place.
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            yield Path(dirpath) / name


def default_roots() -> tuple[Path, ...]:
    """The default search roots (overridable per user via config)."""
    return _DEFAULT_ROOTS


class FileSearchExecutor(CommandExecutor):
    """Finds files matching the search query across the configured roots."""

    def __init__(
        self,
        roots: Iterable[Path | str] | None = None,
        walk: Callable[[Path], Iterable[Path]] | None = None,
        limit: int = 5,
    ) -> None:
        """
        Args:
            roots: Directories to search. Defaults to :func:`default_roots`.
            walk: Callable ``root -> iterable of Path``. Defaults to
                :func:`_default_walk`.
            limit: Maximum number of matches to report.
        """
        self._roots = [
            Path(r).expanduser() for r in (roots if roots is not None else default_roots())
        ]
        self._walk = walk or _default_walk
        self._limit = limit

    def can_handle(self, intent: ParsedIntent) -> bool:
        return intent.intent is IntentType.SEARCH_FILES

    def execute(self, intent: ParsedIntent) -> ExecutionResult:
        query = (intent.entities.get("query") or intent.entities.get("file") or "").strip()
        if not query:
            return ExecutionResult(
                success=False,
                response_text="What would you like me to look for?",
                detail="SEARCH_FILES intent with no query/file entity",
            )

        matches: list[Path] = []
        needle = query.lower()
        for root in self._roots:
            if not root.exists():
                continue
            for path in self._walk(root):
                if needle in path.name.lower():
                    matches.append(path)
                    if len(matches) >= self._limit:
                        break
            if len(matches) >= self._limit:
                break

        if not matches:
            return ExecutionResult(
                success=True,
                response_text=f"I couldn't find anything matching {query!r}.",
                detail=f"0 matches for {query!r} across {len(self._roots)} root(s)",
            )

        names = ", ".join(p.name for p in matches[: self._limit])
        paths_detail = "; ".join(str(p) for p in matches[: self._limit])
        return ExecutionResult(
            success=True,
            response_text=f"I found {len(matches)} match{'' if len(matches) == 1 else 'es'}: {names}.",
            detail=paths_detail,
        )
