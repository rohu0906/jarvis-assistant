#!/usr/bin/env python3
"""
Unit tests for the Intent Parser module (HybridIntentParser + base contracts).

Follows the same standalone runner pattern as test_tts.py — no pytest
required. Run with:  python tests/unit/test_parser.py

All heavy dependencies (rapidfuzz, spaCy, the LLM client) are mocked or
optional so the tests run with no model files, hardware, or network.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path

# Add project root to path (same pattern as test_tts.py / test_db.py)
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from jarvis.parser.base import (  # noqa: E402
    IntentParser,
    IntentType,
    ParsedIntent,
)
from jarvis.parser.intent_parser import (  # noqa: E402
    HybridIntentParser,
    Rule,
    _default_rules,
)

# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


@dataclass
class _FakeEnt:
    text: str
    label_: str


class _FakeDoc:
    def __init__(self, ents):
        self.ents = ents


class _FakeNLP:
    """Minimal stand-in for a spaCy Language object."""

    def __init__(self, ents):
        self._ents = ents

    def __call__(self, text: str) -> _FakeDoc:
        return _FakeDoc(self._ents)


def _registry() -> dict:
    return {
        "VS Code": ["vscode", "visual studio code", "code"],
        "Chrome": ["google chrome", "chromium"],
        "Spotify": [],
    }


# ---------------------------------------------------------------------------
# Tests: base contracts
# ---------------------------------------------------------------------------


def test_intent_type_is_str_enum():
    """IntentType members must serialize as their plain string value."""
    assert IntentType.OPEN_APP == "OPEN_APP"
    assert str(IntentType.SYSTEM_CTRL) in ("IntentType.SYSTEM_CTRL", "SYSTEM_CTRL")
    # json-serializable
    json.dumps({k: v.value for k, v in IntentType.__members__.items()})
    print("  intent_type_is_str_enum passed")


def test_parsed_intent_defaults():
    """ParsedIntent should carry safe defaults."""
    p = ParsedIntent(intent=IntentType.UNKNOWN)
    assert p.entities == {}
    assert p.raw_text == ""
    assert p.confidence == 1.0
    assert p.plugin_name is None
    assert p.source == "default"
    print("  parsed_intent_defaults passed")


def test_parser_is_abstract_abc():
    """IntentParser must be an ABC that cannot be instantiated directly."""
    import abc

    assert issubclass(IntentParser, abc.ABC)
    try:
        IntentParser()  # type: ignore[abstract]
        raise AssertionError("IntentParser() should raise TypeError")
    except TypeError:
        pass
    assert isinstance(HybridIntentParser(), IntentParser)
    print("  parser_is_abstract_abc passed")


# ---------------------------------------------------------------------------
# Tests: constructor validation
# ---------------------------------------------------------------------------


def test_constructor_rejects_bad_fuzzy_threshold():
    """fuzzy_threshold outside [0, 100] must raise ValueError."""
    for bad in (-1, 101, 200, -50):
        try:
            HybridIntentParser(fuzzy_threshold=bad)
            raise AssertionError(f"threshold={bad} should raise ValueError")
        except ValueError:
            pass
    # Boundary values are fine
    HybridIntentParser(fuzzy_threshold=0)
    HybridIntentParser(fuzzy_threshold=100)
    print("  constructor_rejects_bad_fuzzy_threshold passed")


def test_constructor_no_registry():
    """A parser with no app registry should still construct cleanly."""
    p = HybridIntentParser()
    assert p._app_registry == {}
    print("  constructor_no_registry passed")


# ---------------------------------------------------------------------------
# Tests: stage 1 — rule-based regex
# ---------------------------------------------------------------------------


def test_rule_system_ctrl_volume():
    p = HybridIntentParser()
    r = p.parse("turn the volume up")
    assert r.intent is IntentType.SYSTEM_CTRL
    assert r.entities.get("target") == "volume"
    assert r.entities.get("action") == "up"
    assert r.source == "regex"
    assert r.confidence == 0.95
    print("  rule_system_ctrl_volume passed")


def test_rule_system_ctrl_brightness():
    p = HybridIntentParser()
    r = p.parse("turn the brightness down")
    assert r.intent is IntentType.SYSTEM_CTRL
    assert r.entities.get("target") == "brightness"
    assert r.entities.get("action") == "down"
    print("  rule_system_ctrl_brightness passed")


def test_rule_system_ctrl_shutdown():
    p = HybridIntentParser()
    r = p.parse("shut down the computer")
    assert r.intent is IntentType.SYSTEM_CTRL
    assert r.source == "regex"
    print("  rule_system_ctrl_shutdown passed")


def test_rule_search_files_query():
    p = HybridIntentParser()
    r = p.parse("find my invoices")
    assert r.intent is IntentType.SEARCH_FILES
    assert r.entities.get("query") == "my invoices"
    print("  rule_search_files_query passed")


def test_rule_search_files_where_are():
    p = HybridIntentParser()
    r = p.parse("where are my tax files")
    assert r.intent is IntentType.SEARCH_FILES
    assert r.entities.get("query") == "my tax files"
    print("  rule_search_files_where_are passed")


# ---------------------------------------------------------------------------
# Tests: stage 1 + 2 — fuzzy app resolution
# ---------------------------------------------------------------------------


def test_open_app_resolves_canonical_name():
    p = HybridIntentParser(app_registry=_registry())
    r = p.parse("open vs code")
    assert r.intent is IntentType.OPEN_APP
    # Display casing must be preserved from the registry.
    assert r.entities.get("app") == "VS Code"
    print("  open_app_resolves_canonical_name passed")


def test_open_app_alias_match():
    p = HybridIntentParser(app_registry=_registry())
    r = p.parse("open visual studio code")
    assert r.intent is IntentType.OPEN_APP
    assert r.entities.get("app") == "VS Code"
    print("  open_app_alias_match passed")


def test_bare_app_name_fuzzy_stage():
    """A bare name (no verb) should be caught by the fuzzy stage."""
    p = HybridIntentParser(app_registry=_registry())
    r = p.parse("chrome")
    assert r.intent is IntentType.OPEN_APP
    assert r.entities.get("app") == "Chrome"
    assert r.source == "fuzzy"
    print("  bare_app_name_fuzzy_stage passed")


def test_unresolved_app_falls_through():
    """An open-app verb match with an unknown target stays OPEN_APP, but
    keeps the raw name (not a registry hit) so the executor can attempt it.
    The fuzzy stage is NOT the source because the rule already matched."""
    p = HybridIntentParser(app_registry=_registry())
    r = p.parse("open totally-unrecognizable-app-zzz")
    assert r.intent is IntentType.OPEN_APP
    assert r.entities.get("app") == "totally-unrecognizable-app-zzz"
    assert r.source == "regex"
    print("  unresolved_app_falls_through passed")


def test_open_app_strips_leading_article():
    """A spoken article must not leak into the app entity.

    The M2 exit-criterion phrases are "open THE terminal" / "open the notepad";
    the OPEN_APP rule otherwise captures "the terminal" verbatim, which no
    launch-map key matches. Regression: article is stripped before
    registry resolution and, for an unresolvable target, before fall-through.
    """
    # "terminal" is not in this test registry, so the rule stage falls
    # through with the raw entity -- but the article is STILL stripped,
    # so the executor's launch-map keys on "terminal", not "the terminal".
    p = HybridIntentParser(app_registry=_registry())
    r = p.parse("open the terminal")
    assert r.intent is IntentType.OPEN_APP
    assert r.entities.get("app") == "terminal"

    # Without any registry: same article stripping on the raw entity.
    p2 = HybridIntentParser()
    r2 = p2.parse("open the notepad")
    assert r2.intent is IntentType.OPEN_APP
    assert r2.entities.get("app") == "notepad"

    # Articles must not eat part of a real name ("a chrome" -> "Chrome").
    p3 = HybridIntentParser(app_registry=_registry())
    r3 = p3.parse("open a chrome")
    assert r3.entities.get("app") == "Chrome"
    print("  open_app_strips_leading_article passed")


def test_register_app_runtime():
    p = HybridIntentParser()
    p.register_app("Notepad", ["notepad", "notepad++"])
    r = p.parse("open notepad")
    assert r.intent is IntentType.OPEN_APP
    assert r.entities.get("app") == "Notepad"
    print("  register_app_runtime passed")


def test_add_rule_runtime():
    p = HybridIntentParser()
    import re

    p.add_rule(
        Rule(
            IntentType.PLUGIN,
            re.compile(r"^play\s+(?P<track>.+)$", re.IGNORECASE),
            {"track": "track"},
        )
    )
    r = p.parse("play bohemian rhapsody")
    assert r.intent is IntentType.PLUGIN
    assert r.entities.get("track") == "bohemian rhapsody"
    print("  add_rule_runtime passed")


# ---------------------------------------------------------------------------
# Tests: stage 3 — spaCy NER
# ---------------------------------------------------------------------------


def test_ner_extracts_url():
    nlp = _FakeNLP([_FakeEnt("https://example.com", "URL")])
    p = HybridIntentParser(nlp=nlp, app_registry=None)
    # Transcript that matches no verb rule and no fuzzy app — NER claims it.
    r = p.parse("look at this website https://example.com")
    assert r.intent is IntentType.SEARCH_FILES
    assert r.source == "ner"
    assert r.entities.get("url") == "https://example.com"
    print("  ner_extracts_url passed")


def test_ner_extracts_file_entity():
    nlp = _FakeNLP([_FakeEnt("report.pdf", "FILE")])
    p = HybridIntentParser(nlp=nlp, app_registry=None)
    # A non-rule transcript that NER should claim.
    r = p.parse("the report pdf is important")
    assert r.intent is IntentType.SEARCH_FILES
    assert r.source == "ner"
    assert r.entities.get("file") == "report.pdf"
    print("  ner_extracts_file_entity passed")


def test_ner_no_ents_falls_through():
    """When NER finds nothing, it must not claim the intent."""
    nlp = _FakeNLP([])  # no entities
    p = HybridIntentParser(nlp=nlp, app_registry=None)
    r = p.parse("totally random gibberish zzz")
    assert r.source != "ner"
    print("  ner_no_ents_falls_through passed")


def test_ner_unavailable_model():
    """When nlp is None and the model can't load, NER is skipped safely."""
    p = HybridIntentParser(nlp=None, nlp_model_name="definitely_missing_model_zzz")
    r = p.parse("hello there my friend")
    # Should not crash; should fall through to default LLM_QUERY.
    assert r.intent is IntentType.LLM_QUERY
    assert r.source == "default"
    print("  ner_unavailable_model passed")


# ---------------------------------------------------------------------------
# Tests: stage 4 — LLM fallback
# ---------------------------------------------------------------------------


def test_llm_fallback_json():
    def fake_llm(prompt: str) -> str:
        return json.dumps(
            {"intent": "LLM_QUERY", "entities": {"topic": "recursion"}, "confidence": 0.8}
        )

    p = HybridIntentParser(llm_client=fake_llm)
    r = p.parse("explain how recursion works in python")
    assert r.intent is IntentType.LLM_QUERY
    assert r.source == "llm"
    assert r.entities.get("topic") == "recursion"
    assert abs(r.confidence - 0.8) < 1e-9
    print("  llm_fallback_json passed")


def test_llm_plugin_intent_with_name():
    def fake_llm(prompt: str) -> str:
        return json.dumps(
            {"intent": "PLUGIN", "entities": {}, "confidence": 0.9, "plugin_name": "weather"}
        )

    p = HybridIntentParser(llm_client=fake_llm)
    r = p.parse("whats the weather like in tokyo")
    assert r.intent is IntentType.PLUGIN
    assert r.plugin_name == "weather"
    print("  llm_plugin_intent_with_name passed")


def test_llm_non_json_falls_back_to_default():
    def fake_llm(prompt: str) -> str:
        return "I cannot parse that, sorry."  # not JSON

    p = HybridIntentParser(llm_client=fake_llm)
    r = p.parse("some ambiguous thing")
    assert r.source != "llm"
    print("  llm_non_json_falls_back_to_default passed")


def test_llm_client_exception_safe():
    def fake_llm(prompt: str) -> str:
        raise RuntimeError("model exploded")

    p = HybridIntentParser(llm_client=fake_llm)
    r = p.parse("whatever")
    # Client failure must not propagate; degrade to default.
    assert r.source == "default"
    print("  llm_client_exception_safe passed")


def test_no_llm_defaults_to_llm_query():
    """With no client and no stage matching, default is LLM_QUERY @ 0.3."""
    p = HybridIntentParser()
    r = p.parse("tell me something fascinating")
    assert r.intent is IntentType.LLM_QUERY
    assert r.confidence == 0.3
    assert r.source == "default"
    print("  no_llm_defaults_to_llm_query passed")


# ---------------------------------------------------------------------------
# Tests: edge cases
# ---------------------------------------------------------------------------


def test_empty_transcript():
    p = HybridIntentParser()
    r = p.parse("")
    assert r.intent is IntentType.UNKNOWN
    assert r.confidence == 0.0
    r2 = p.parse(None)  # type: ignore[arg-type]
    assert r2.intent is IntentType.UNKNOWN
    print("  empty_transcript passed")


def test_whitespace_transcript():
    p = HybridIntentParser()
    r = p.parse("   \t\n ")
    assert r.intent is IntentType.UNKNOWN
    assert r.confidence == 0.0
    print("  whitespace_transcript passed")


def test_default_rules_are_deterministic():
    """_default_rules() should always return the same intent count."""
    rules_a = _default_rules()
    rules_b = _default_rules()
    assert len(rules_a) == len(rules_b)
    intents_a = [r.intent for r in rules_a]
    intents_b = [r.intent for r in rules_b]
    assert intents_a == intents_b
    print("  default_rules_are_deterministic passed")


def test_raw_text_preserved():
    p = HybridIntentParser()
    original = "   find my notes   "
    r = p.parse(original)
    assert r.raw_text == original.strip()
    print("  raw_text_preserved passed")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def main():
    tests = [
        test_intent_type_is_str_enum,
        test_parsed_intent_defaults,
        test_parser_is_abstract_abc,
        test_constructor_rejects_bad_fuzzy_threshold,
        test_constructor_no_registry,
        test_rule_system_ctrl_volume,
        test_rule_system_ctrl_brightness,
        test_rule_system_ctrl_shutdown,
        test_rule_search_files_query,
        test_rule_search_files_where_are,
        test_open_app_resolves_canonical_name,
        test_open_app_alias_match,
        test_bare_app_name_fuzzy_stage,
        test_unresolved_app_falls_through,
        test_open_app_strips_leading_article,
        test_register_app_runtime,
        test_add_rule_runtime,
        test_ner_extracts_url,
        test_ner_extracts_file_entity,
        test_ner_no_ents_falls_through,
        test_ner_unavailable_model,
        test_llm_fallback_json,
        test_llm_plugin_intent_with_name,
        test_llm_non_json_falls_back_to_default,
        test_llm_client_exception_safe,
        test_no_llm_defaults_to_llm_query,
        test_empty_transcript,
        test_whitespace_transcript,
        test_default_rules_are_deterministic,
        test_raw_text_preserved,
    ]
    for t in tests:
        t()
    print(f"\nAll {len(tests)} parser tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
