# Jarvis Project Handoff - Milestone 3 (LLM Integration)

## Current State

### Git Branch and History
The repository is on the `develop` branch with the following recent commits (last 25):
```
23043cc feat(demo): add --wake-threshold flag (default 0.35) so wake sensitivity is tunable without code edits
7d3056a fix(app-launcher): open cmd with /k so 'open terminal' shows a persistent window
cb7044f fix(stt,parser): strip trailing punctuation before rule match; pin whisper language to en; add --execute voice mode to round-trip demo
0f2bf99 fix(execution): accept natural system-control phrasings ('increase volume', 'raise volume') and fall back Windows terminal to cmd
d460420 fix(parser): strip leading article from OPEN_APP target ('open the terminal' -> terminal) + regression test
64a9275 test: retire duplicate integration suite; coverage merged into test_voice_to_execution.py
f2e506a test: merge real-DB-repo coverage into voice->execution integration test (6/6)
a9d4b44 merge: pull latest changes from origin/develop
9552228 fix: integration test uses direct DB query for audit verification
375c4a1 test: M2 voice->execution integration test with mock audio input (fixture WAV + fake STT seam, real parser+executor+security)
fcb7bad feat: add M2 voice->execution integration test
5dc763e fix(lint): ruff format fixes in execution/ + lint fixes in llm/ (CI #52/#53 blocker); ignore tool caches
b624031 feat(nlu): add HybridIntentParser (regex - rapidfuzz - spaCy NER - LLM)
```

### Milestone 2 Completion
- **Milestone 1 (Voice Pipeline)**: Completed and verified. All tests pass.
- **Milestone 2 (Execution Engine & Security)**: Completed and verified. All 113 unit tests pass, and the 8 integration tests are green. The `test_voice_to_execution.py` confirms the full end-to-end pipeline works.

## Milestone 3: LLM Integration

### Tasks (Owner: Dev A)
1.  **llama-cpp-python subprocess manager** (File: `src/jarvis/llm/llama_manager.py` - to be created): Server starts, health check passes.
2.  **Chat completions client (streaming)** (File: `src/jarvis/llm/llama_client.py` - exists but needs integration): Streams tokens, returns full response.
3.  **Conversation history (SQLite + context window)** (File: `src/jarvis/parser/` - to be created): Last 10 turns included in LLM prompt.
4.  **Sentence-streaming from LLM to TTS** (File: `src/jarvis/tts/` - to be created): First sentence spoken while LLM generates rest.
5.  **Unit tests for LLM manager** (Both): Mock server tests pass.

### Current LLM Client Status
The `llama_client.py` module is present and implements a non-networking HTTP client for llama-server's OpenAI-compatible API. It uses `urllib` and is designed to be testable without a running server.

### Next Steps
1.  **Create the LLM Manager**: Implement the `LlamaManager` class to handle the subprocess (startup, health checks, shutdown).
2.  **Integrate with Parser**: Wire the `LlamaClient` into the `HybridIntentParser` for the `LLM_QUERY` intent.
3.  **Implement Conversation Context**: Add the logic to store and retrieve the last 10 conversation turns from the SQLite database.
4.  **Set up Unit Tests**: Create mock tests for the LLM manager and the conversation context retrieval.

You are now ready to start implementing the LlamaManager and integrating it with the existing codebase. The project is in a clean, tested state and ready for Milestone 3 work. Let's get started!