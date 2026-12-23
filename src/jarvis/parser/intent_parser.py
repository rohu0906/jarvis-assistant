"""
Hybrid Intent Parser.

Combines four resolution stages, cheapest-first, and returns the first
result that clears a confidence bar:

1. **Rule-based regex** — deterministic, pre-compiled patterns for the
   high-frequency commands (system control, file search, app launch).
2. **rapidfuzz fuzzy matching** — resolves an app name against the local
   registry, tolerant to STT mis-transcriptions.
3. **spaCy NER** — extracts named entities (files, URLs, system targets)
   to populate ``entities``.
4. **LLM fallback** — sends the transcript to a local LLM client that
   returns structured JSON, used only for ambiguous free-form queries.

``rapidfuzz``, ``spaCy``, and the LLM client are all treated as optional
so the module can be imported and unit-tested without any of them
installed. Each is imported lazily (or injected) and degrades gracefully.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .base import IntentParser, IntentType, ParsedIntent

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Rule:
    """A single regex rule that maps a transcript pattern to an intent.

    Attributes:
        intent: The :class:`IntentType` this rule asserts.
        pattern: A compiled regex. Use named groups to capture entities.
        entity_map: Mapping of named-group → entity-key. A group named
            ``app`` that appears in ``entity_map`` as ``"app"`` is stored
            under ``entities["app"]``. Groups absent from the match are
            skipped.
    """

    intent: IntentType
    pattern: re.Pattern
    entity_map: Mapping[str, str] = field(default_factory=dict)


# The OPEN_APP verb rule captures everything after the verb, so a spoken
# article leaks into the entity ("open the terminal" -> "the terminal").
# Strip a single leading article so the fuzzy registry resolves the real
# app name (the launch maps key on "terminal", not "the terminal").
_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)

# Verbs that imply an action when no explicit action word is spoken
# ("raise the volume" -> up, "mute the volume" -> mute).
_VERB_ACTION_MAP = {
    "turn": None,  # turn needs an explicit action (turn up / down / mute)
    "raise": "up",
    "increase": "up",
    "set": None,  # set needs an explicit value/action
    "make": None,
    "get": None,
    "mute": "mute",
    "unmute": "unmute",
    "lower": "down",
    "decrease": "down",
}


def _strip_leading_article(target: str) -> str:
    """Drop one leading article ('the'/'a'/'an') from an app target."""
    return _LEADING_ARTICLE_RE.sub("", target, count=1).strip()


# ---------------------------------------------------------------------------
# Default rules (kept module-level so they are compiled once)
# ---------------------------------------------------------------------------

_C = re.IGNORECASE


def _default_rules() -> list[Rule]:
    """The built-in rule set. Plugins may append to this via
    :meth:`HybridIntentParser.add_rule`."""
    return [
        # --- System control ------------------------------------------------
        # Accepts verb-first ("turn the volume up"), action-first
        # ("increase volume", "turn up volume"), and bare ("volume up") phrasings.
        Rule(
            IntentType.SYSTEM_CTRL,
            re.compile(
                r"^(?:please\s+)?"
                r"(?P<verb>turn|set|make|get|mute|unmute|raise|lower|increase|decrease)?"
                r"\s*"
                r"(?P<action_pre>up|down|louder|quieter|toggle|muted?|unmute|on|off)?"
                r"\s*(?:(?:the|my|your|it)\s+)?"
                r"(?P<target>volume|brightness|screen|wifi|wi-fi|bluetooth|music|pc)\s*"
                r"(?:(?:the|my|your|it)\s+)?"
                r"(?P<action_post>up|down|louder|quieter|on|off|muted?|unmute|toggle)?"
                r"\s*$",
                _C,
            ),
            # Both action groups map to "action": the post-target one wins when
            # both are present (dict order: pre is written first, post overwrites).
            {"target": "target", "action_pre": "action", "action_post": "action"},
        ),
        Rule(
            IntentType.SYSTEM_CTRL,
            re.compile(
                r"^(?:please\s+)?(?:shut\s*down|shut\s+down|restart|reboot|lock|sign\s*out)"
                r"(?:\s+the\s+(?:system|computer|machine|pc|screen))?$",
                _C,
            ),
        ),
        # --- File search ---------------------------------------------------
        Rule(
            IntentType.SEARCH_FILES,
            re.compile(
                r"^(?:find|search(?:\s+for)?|locate|where(?:\s+is|\s+are)?)\s+" r"(?P<query>.+)$",
                _C,
            ),
            {"query": "query"},
        ),
        # --- Open / launch an app ----------------------------------------
        # The verb + target is captured; the target is then resolved via
        # fuzzy matching against the app registry in ``_resolve_app``.
        Rule(
            IntentType.OPEN_APP,
            re.compile(
                r"^(?:please\s+)?(?:open|launch|start|run|fire\s*up|bring\s+up)\s+" r"(?P<app>.+)$",
                _C,
            ),
            {"app": "app"},
        ),
    ]


# ---------------------------------------------------------------------------
# Hybrid parser
# ---------------------------------------------------------------------------


class HybridIntentParser(IntentParser):
    """Default :class:`IntentParser` — regex → fuzzy → NER → LLM.

    All heavy dependencies are optional:

    - ``rapidfuzz`` is imported lazily; if unavailable, a ``difflib``
      fallback is used.
    - ``spaCy`` is loaded lazily (or injected via ``nlp``); if the model
      is missing the NER stage is skipped.
    - The LLM client (``llm_client``) is optional; if ``None`` the
      fallback stage is skipped and the parser degrades to
      ``LLM_QUERY`` / ``UNKNOWN``.
    """

    def __init__(
        self,
        app_registry: Mapping[str, Sequence[str]] | None = None,
        rules: Sequence[Rule] | None = None,
        fuzzy_threshold: int = 80,
        llm_client: Callable[[str], str] | None = None,
        nlp: Any | None = None,
        nlp_model_name: str = "en_core_web_sm",
    ) -> None:
        """Construct the parser. Nothing heavy is loaded until first use.

        Args:
            app_registry: Canonical app name → list of aliases/keywords,
                e.g. ``{"VS Code": ["visual studio code", "vscode", "code"]}``.
                Names and aliases are lower-cased for matching.
            rules: Custom rule list. Defaults to :func:`_default_rules`.
            fuzzy_threshold: Minimum rapidfuzz score (0-100) to accept a
                fuzzy app match. Higher = stricter.
            llm_client: A callable ``str -> str`` that returns a JSON string
                of the form ``{"intent": "...", "entities": {...}}``.
            nlp: A pre-loaded ``spacy`` ``Language`` object. If ``None`` it
                is loaded lazily from ``nlp_model_name`` on first NER call.
            nlp_model_name: spaCy model name to load when ``nlp`` is ``None``.

        Raises:
            ValueError: If ``fuzzy_threshold`` is outside ``[0, 100]``.
        """
        if not 0 <= fuzzy_threshold <= 100:
            raise ValueError(f"fuzzy_threshold must be in [0, 100], got {fuzzy_threshold}")

        self._rules: list[Rule] = list(rules) if rules is not None else _default_rules()
        self._fuzzy_threshold = fuzzy_threshold
        self._llm_client = llm_client

        # Lower-cased, alias-merged app registry. Keys are the
        # lower-cased canonical name; values are lower-cased aliases
        # (including the canonical itself).
        self._app_registry: dict[str, list[str]] = {}
        # Lower-cased canonical -> original canonical casing, so the
        # resolved entity preserves the display name ("VS Code").
        self._canonical_by_lower: dict[str, str] = {}
        if app_registry:
            for canonical, aliases in app_registry.items():
                self._app_registry[canonical.lower()] = [a.lower() for a in [canonical, *aliases]]
                self._canonical_by_lower[canonical.lower()] = canonical

        self._nlp = nlp
        self._nlp_model_name = nlp_model_name
        self._nlp_loaded = nlp is not None

    # ------------------------------------------------------------------
    # Registration helpers
    # ------------------------------------------------------------------

    def add_rule(self, rule: Rule) -> None:
        """Append a custom :class:`Rule` (used by plugins)."""
        self._rules.append(rule)

    def register_app(self, canonical: str, aliases: Sequence[str] = ()) -> None:
        """Register a canonical app name plus any aliases for fuzzy match."""
        self._app_registry[canonical.lower()] = [a.lower() for a in [canonical, *aliases]]
        self._canonical_by_lower[canonical.lower()] = canonical

    # ------------------------------------------------------------------
    # IntentParser contract
    # ------------------------------------------------------------------

    def parse(self, transcript: str) -> ParsedIntent:
        """Resolve *transcript* into a :class:`ParsedIntent`.

        Runs the four stages in order and returns the first result that
        is not ``None``. Nonsensical or empty input yields a low-confidence
        ``UNKNOWN`` intent rather than raising.
        """
        text = (transcript or "").strip()
        # Whisper routinely appends a terminal period ("increase volume.");
        # the rule regexes are anchored, so drop trailing punctuation from
        # the match text (raw_text keeps the original string).
        text = text.rstrip(".,!?;:")
        if not text:
            return ParsedIntent(
                intent=IntentType.UNKNOWN, raw_text=transcript or "", confidence=0.0
            )

        raw = ParsedIntent(
            intent=IntentType.UNKNOWN,
            raw_text=text,
        )

        # Stage 1 — rule-based regex
        result = self._stage_rules(text, raw)
        if result is not None:
            return result

        # Stage 2 — fuzzy app-name matching
        result = self._stage_fuzzy(text, raw)
        if result is not None:
            return result

        # Stage 3 — spaCy NER
        result = self._stage_ner(text, raw)
        if result is not None:
            return result

        # Stage 4 — LLM fallback
        result = self._stage_llm(text, raw)
        if result is not None:
            return result

        # Default: treat as a free-form question for the LLM.
        raw.intent = IntentType.LLM_QUERY
        raw.confidence = 0.3
        raw.source = "default"
        return raw

    # ------------------------------------------------------------------
    # Stage 1: rule-based regex
    # ------------------------------------------------------------------

    def _stage_rules(self, text: str, base: ParsedIntent) -> ParsedIntent | None:
        """Try each compiled rule; first hit wins.

        For an ``OPEN_APP`` hit the captured target is resolved through
        the fuzzy app registry to fill in the canonical name.
        """
        for rule in self._rules:
            m = rule.pattern.search(text)
            if not m:
                continue

            entities: dict[str, str] = {}
            for group_name, entity_key in rule.entity_map.items():
                value = m.group(group_name)
                if value is None:
                    continue
                value = value.strip()
                # App targets leak a spoken article ("open the terminal" ->
                # "the terminal"); strip it so the fuzzy registry and the
                # execution launch-maps (keyed on "terminal") resolve it.
                if entity_key == "app":
                    value = _strip_leading_article(value)
                entities[entity_key] = value

            base.intent = rule.intent
            base.entities = entities
            base.source = "regex"
            base.confidence = 0.95

            # A bare "raise the volume" / "mute the volume" carries the meaning
            # in the verb, not an explicit action word — infer it.
            if rule.intent is IntentType.SYSTEM_CTRL and not entities.get("action"):
                try:
                    verb = (m.group("verb") or "").lower()
                except IndexError:  # other SYSTEM_CTRL rules have no "verb" group
                    verb = ""
                inferred = _VERB_ACTION_MAP.get(verb)
                if inferred is not None:
                    entities["action"] = inferred

            # Resolve the raw app target to a canonical registry name.
            if rule.intent is IntentType.OPEN_APP and entities.get("app"):
                resolved, score = self._resolve_app(entities["app"])
                if resolved is not None:
                    base.entities["app"] = resolved
                    base.confidence = round(max(base.confidence, score / 100.0), 3)
                    base.source = "regex+fuzzy"
            return base

        return None

    # ------------------------------------------------------------------
    # Stage 2: fuzzy app-name matching
    # ------------------------------------------------------------------

    def _stage_fuzzy(self, text: str, base: ParsedIntent) -> ParsedIntent | None:
        """Direct fuzzy match of the whole transcript against the app registry.

        Catches "just the name" style commands ("code", "vs code") that
        slip past the verb-based rules.
        """
        if not self._app_registry:
            return None
        resolved, score = self._resolve_app(text)
        if resolved is None or score < self._fuzzy_threshold:
            return None
        base.intent = IntentType.OPEN_APP
        base.entities = {"app": resolved}
        base.source = "fuzzy"
        base.confidence = round(score / 100.0, 3)
        return base

    def _resolve_app(self, target: str) -> tuple[str | None, int]:
        """Fuzzy-resolve *target* to a canonical registry app name.

        Returns:
            ``(canonical_name, score)`` on a match, or ``(None, 0)`` when
            nothing in the registry scores high enough.

        Uses rapidfuzz's ``WRatio`` when available and falls back to
        ``difflib`` (scaled to a 0-100 range) otherwise.
        """
        target_l = _strip_leading_article(target).lower()
        if not target_l:
            return None, 0

        fuzz: Any = None
        try:
            from rapidfuzz import fuzz
        except Exception:  # pragma: no cover - rapidfuzz is a core dep
            fuzz = None

        best_key: str | None = None
        best_score = 0

        for lower_canonical, aliases in self._app_registry.items():
            scores = [self._score(target_l, alias, fuzz) for alias in aliases]
            alias_score = max(scores) if scores else 0
            if alias_score > best_score:
                best_score = alias_score
                best_key = lower_canonical

        if best_key is not None and best_score >= self._fuzzy_threshold:
            # Return the display casing when known, else the lowercase key.
            display = self._canonical_by_lower.get(best_key, best_key)
            return display, int(best_score)
        return None, 0

    @staticmethod
    def _score(a: str, b: str, fuzz: Any) -> int:
        """Score similarity of two strings on a 0-100 scale."""
        if fuzz is not None:
            return int(fuzz.WRatio(a, b))
        # difflib fallback: SequenceMatcher ratio is [0,1]; scale to 100.
        import difflib

        return int(difflib.SequenceMatcher(None, a, b).ratio() * 100)

    # ------------------------------------------------------------------
    # Stage 3: spaCy NER
    # ------------------------------------------------------------------

    def _stage_ner(self, text: str, base: ParsedIntent) -> ParsedIntent | None:
        """Extract named entities with spaCy.

        Only claims the intent when it actually finds something useful
        (a URL, a file path, or a system target); otherwise returns
        ``None`` so a later stage can handle it.
        """
        nlp = self._ensure_nlp()
        if nlp is None:
            return None

        doc = nlp(text)
        urls = [e.text for e in doc.ents if e.label_ in ("URL", "WORK_OF_ART")]
        file_terms = ("FILE", "FILENAME", "PATH")
        files = [e.text for e in doc.ents if e.label_ in file_terms]

        entities: dict[str, str] = {}
        if urls:
            entities["url"] = " ".join(urls)
        if files:
            entities["file"] = " ".join(files)

        if not entities:
            return None

        base.intent = IntentType.SEARCH_FILES
        base.entities = entities
        base.source = "ner"
        base.confidence = 0.7
        return base

    def _ensure_nlp(self) -> Any:
        """Lazily load the spaCy model; return ``None`` if unavailable."""
        if self._nlp_loaded:
            return self._nlp
        if self._nlp is None:
            try:
                import spacy

                self._nlp = spacy.load(self._nlp_model_name)
                logger.info("Loaded spaCy model: %s", self._nlp_model_name)
            except Exception as exc:  # pragma: no cover - model often absent
                logger.debug("spaCy model %r unavailable: %s", self._nlp_model_name, exc)
                return None
        self._nlp_loaded = True
        return self._nlp

    # ------------------------------------------------------------------
    # Stage 4: LLM fallback
    # ------------------------------------------------------------------

    def _stage_llm(self, text: str, base: ParsedIntent) -> ParsedIntent | None:
        """Delegate to the LLM client for ambiguous free-form queries."""
        if self._llm_client is None:
            return None

        prompt = (
            "Classify the following voice command. Respond with JSON of the "
            'form {"intent": <OPEN_APP|SEARCH_FILES|SYSTEM_CTRL|LLM_QUERY|PLUGIN>, '
            '"entities": {<key>: <value>}, "confidence": <0..1>}.\n'
            f"Command: {text}"
        )
        try:
            raw_response = self._llm_client(prompt)
        except Exception as exc:  # pragma: no cover - client failure
            logger.warning("LLM intent client failed: %s", exc)
            return None

        return self._parse_llm_response(raw_response, base)

    def _parse_llm_response(self, raw_response: str, base: ParsedIntent) -> ParsedIntent | None:
        """Parse and validate the LLM's JSON output into a ParsedIntent."""
        try:
            data = json.loads(raw_response)
        except (json.JSONDecodeError, TypeError):
            logger.debug("LLM returned non-JSON: %r", raw_response[:200])
            return None

        if not isinstance(data, dict):
            return None

        intent_str = str(data.get("intent", "")).upper()
        try:
            intent = IntentType(intent_str)
        except ValueError:
            intent = IntentType.LLM_QUERY

        entities = data.get("entities")
        if not isinstance(entities, dict):
            entities = {}

        try:
            confidence = float(data.get("confidence", 0.5))
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = max(0.0, min(1.0, confidence))

        base.intent = intent
        base.entities = entities
        base.confidence = confidence
        base.source = "llm"
        base.plugin_name = data.get("plugin_name")
        return base
