# Jarvis — M2 Closeout + M3 Prep Handoff: Dev B → Dev A

**Date:** 2026-12-25 · **From:** Dev B (Dhanu) · **Branch:** `develop`
**Your copy:** pull latest `develop` into `H:\jarvis` (PowerShell, as usual).
⚠️ **At the time of writing, the final M2 batch is not yet pushed** — one commit
(`fix: CoreAudio HRESULT mask + start-based shell launches + small STT default + VAD silence gate`)
is in flight; M2 was verified live on Dhanu's box *before* that push. Pull after it lands.

> This file is tracked in the repo so you get it when you pull.
> Dhanu's rolling personal session notes live in `HANDOFF_TO_NEW_SESSION.md` (gitignored) — ignore that one.

---
## 1. M2 is CLOSED — live-verified on Dhanu's Windows 11 machine

The M2 exit criteria from `06_Implementation_Plan.md` ("Hey Jarvis, open the terminal" and
"Hey Jarvis, turn the volume up" execute correctly) passed in a live voice round-trip:

- "open terminal" → visible PowerShell window that **stays open**
- "turn the volume up" / "decrease the volume" / "mute" / "unmute" → taskbar slider moves
  the right direction, and **volume-down no longer mutes** (see §4)

### How to verify it yourself (full M2 exit-criteria re-check)

PowerShell, from `H:\jarvis`:

```powershell
cd H:\jarvis
.\.venv\Scripts\Activate.ps1
python scripts\round_trip_demo.py --execute --repeat --wake-threshold 0.35 --record-seconds 5
```

Then speak, per round:
1. "Hey Jarvis" → "open terminal" → confirm a terminal window appears and STAYS open
2. "Hey Jarvis" → "turn the volume up" → confirm the taskbar volume widget goes up ~10%, mute icon untouched
3. "Hey Jarvis" → "decrease the volume" → slider goes down ~10%, **mute icon untouched** (this was the bug we fixed)
4. "Hey Jarvis" → "mute volume" / "unmute volume" → mute state toggles as spoken
5. "Hey Jarvis" → "stop" → loop exits

Useful flags: `--wake-threshold 0.28` (wake word missing), `--record-seconds 5` (STT garbles short clips),
`--model small` (more accurate STT, slower first run — it downloads the model from Hugging Face on first use).

---
## 2. STT: what changed and the model decision (Dhanu's call, 2026-12-23)

**Decision: English-only for now. Multilingual only AFTER a user-ready assistant exists.**

Long-run path (so your M3/LM work doesn't fight it):
`faster-whisper base (default) → small/medium → large-v3 (99 langs, same engine) → whisper.cpp GGML` for the production target.
The frozen `STTEngine` contract (§5.1, `transcribe(bytes) -> TranscriptResult`) is unchanged; only the model
and VAD behaviour moved.

Code changes you'll touch when you build M3:

| File | Change |
|---|---|
| `src/jarvis/stt/stt_engine.py` | Default `model_size` is now `"small"` (was `"tiny"`). New `use_vad=True` flag: before transcribing, Silero VAD `speech_detected()` gates transcription — zero-speech clips return an empty transcript instead of a whisper hallucination ("quiet clip" once came back as "Ciao!"). `filter_speech()` trims to the speech span. `transcribe_file`/`transcribe` unchanged. |
| `src/jarvis/stt/audio_capture.py` | New `filter_speech()` on `AudioCapture` (Silero `get_speech_timestamps` span-trim — first-speech→last-speech, internal pauses preserved). Deliberately NOT frame-deleting — deleting individual frames corrupted words ("decrease the volume" → "degrees volume"). New `speech_detected()` boolean used by the engine gate. |
| `src/jarvis/core/config.py` | `stt.model` default `"small"`; new keys `stt.use_vad` (bool, default true) + `stt.vad_model_path` (str or null); validation for both. |
| `scripts/round_trip_demo.py` | `--model small` default; `--vad-threshold` demo-side energy pre-trim, **default off** (0.0) because the engine's Silero VAD already trims. `--execute` stop-word check now strips trailing punctuation ("stop!" works). |

Note on RAM: `tiny` ≈ 75 MB, `small` ≈ 250 MB, `medium` ≈ 770 MB int8 — all fine on an 8 GB box alongside llama-server. `small` verified live on Dhanu's box.

---
## 3. All commits since your last sync (7d3056a → 248bb14)

Pushed commits reachable on `origin/develop` as of 248bb14:

```
f9bc943  powershell -NoExit terminal fallback; demo stop strips punctuation
6a8ce80  style: ruff format 3 files
345d732  M3 model registry + llm multi-model config validation + CREATE_NEW_CONSOLE + demo polish
23043cc  --wake-threshold flag
7d3056a  cmd /k terminal (superseded by the powershell fallback in f9bc943)
```

Plus one **uncommitted** batch on Dhanu's machine (verify it's pushed before you rely on §4):

```
(f46d535)  M2 exit criteria + STT VAD pipeline + CoreAudio volume + parser unmute + security blocklist
(8fe8242)  fix(lint): python literals in config defaults + RUF012 ClassVar on ctypes _fields_
(248bb14)  style: ruff format config, system_control, stt_engine
```

Key behavioural changes to be aware of:

- **`src/jarvis/execution/app_launcher.py`** — "terminal" now resolves to `cmd /c start "" powershell`
  on boxes without Windows Terminal; `"command prompt"` → `cmd /c start "" cmd`; `"powershell"` →
  `cmd /c start "" powershell`. Bare `cmd`/`powershell` with DEVNULL stdio flash-close, so all three
  shell entries go through `start`. Verified live: windows stay open.
- **`src/jarvis/parser/intent_parser.py`** — SYSTEM_CTRL regex accepts `unmute` verb/actions
  ("unmute the volume" → `SYSTEM_CTRL{volume, unmute}`); verb action-map includes unmute.
- **`src/jarvis/security/security_manager.py`** — app-blocklist matching is now **word-boundary**:
  `powershell.exe` in `blocked_apps` no longer blocks the app name `powershell`. ⚠️ *Your call:*
  is it intended that opening powershell is allowed? If you want shells blocked outright, put
  `"powershell"`/`"cmd"` in `blocked_apps` and we adjust the launch map. Flagging, not deciding.
- **`src/jarvis/llm/model_registry.py` (new)** — M3, your slice's input; see §5.
- **`src/jarvis/execution/system_control.py`** — see §4 (big one).

---
## 4. Windows volume: CoreAudio rewritten, media-key fallback verified working

The old `keybd_event` media-key press (0xAD/0xAE/0xAF) had a real bug on Dhanu's box:
synthesized press+release was read as a long-press, which on Windows 11 maps to **mute** —
so "volume down" also muted the system. **Volume-down now no longer mutes — verified live:**
three consecutive "decrease the volume" commands stepped the slider down three times with
the mute icon untouched.

- `system_control.py` now attempts CoreAudio `IAudioEndpointVolume` first (read-then-set,
  one effect per action — down never touches mute). On Dhanu's box every COM step fails with
  `0x80040154` (`REGDB_E_CLASSNOTREG`), so the **media-key fallback is what actually runs**,
  and empirically it works correctly there.
- Detail strings say `volume up via media key (pressed media key VK 0xAF)`
  or `volume mute toggled`, with ` [CoreAudio unavailable: <error>]` appended on his box.
- If you're on a machine where COM works, Detail shows `volume set to NN% (was NN%)` instead —
  same executor result, more informative audit row.
- Verified media-key VK map: `0xAD` mute, `0xAE` down, `0xAF` up. Do not trust WinUser.h comments.

---
## 5. M3: what's ready for you (your slice), and what we agreed

**Already in `develop` (my slice, done):**
- `ModelRegistry` (`src/jarvis/llm/model_registry.py`): named model specs, active-model switching
  with `on_switch` callback, `client_for(name)` → `LlamaClient` (merges model overrides over the
  base `llm` config dict → `LlamaClient.from_config`). Legacy configs (single `model_path`) map to a
  `"default"` entry automatically. 6 unit tests in `tests/unit/test_model_registry.py`.
- `LlamaClient` (`src/jarvis/llm/llama_client.py`): stdlib-only, injectable transport, drops into the
  parser's `llm_client` slot (`str -> str`).
- Config validation for `llm.models` (mapping) + `llm.active_model` (str) in `config.py`.

**Your remaining M3 slice (per 06_Implementation_Plan.md §M3):**
1. llama.cpp subprocess manager (start/stop/health-check on `llm.server_port`)
2. Chat completions with streaming
3. Conversation history (SQLite + last-10-turns context window)
4. Sentence-streaming from LLM → TTS

M3 exit criterion: "Hey Jarvis, explain how recursion works" → coherent spoken answer < 10 s on 8 GB.

**Frozen contracts (Rule 2 — reject any signature changes):**
`STTEngine`, `TTSEngine`, `IntentParser`, `CommandExecutor` in `docs/05_Backend_Schema.md`.
The `TranscriptResult` fields and `transcribe(bytes, sample_rate)` seam are what your
streaming/history work must keep shape-compatible with.

**Milestones:** M3 is ON HOLD by Dhanu for now — no urgency, but the registry is ready when you are.

---
## 6. Still-open items on your side (unresolved since the M1 audit)

1. Red PR "chore: initial repository scaffold" (`8d36796`) — CI still failing; can block merges to main.
2. **SYSTEM_CTRL risk inconsistency:** `shutdown`/`reboot` are blocked HIGH by the regex blocklist
   while `restart`/`sleep`/`lock` pass MEDIUM — contradicts the policy blocklist.
3. Root scratch scripts `debug_system.py` + `test_all_mics.py` still tracked at repo root — `git rm` them.
4. New flag from §3: does the security policy intentionally allow opening powershell/cmd?

---
## 7. Working rules (agreed between us, hold both of us to these)

1. **Branches only** — `git checkout -b feature/<task> develop`; never push feature work to `develop`
   directly; PRs go through review.
2. **Frozen abstract bases** — no signature changes to `STTEngine` / `TTSEngine` / `IntentParser` /
   `CommandExecutor`.
3. **Before every commit:** `ruff check src/ tests/` and `pytest tests/ -q` must both be clean
   (CI additionally runs `ruff format --check` — format before you commit or CI goes red).

---
## 8. Test/tooling quick reference (your machine is PowerShell)

```powershell
cd H:\jarvis
.\.venv\Scripts\Activate.ps1
python -m pytest tests/ -q                    # full matrix
python -m ruff check src/ tests/              # lint
python -m ruff format --check src/ tests/      # format check (CI replica)
git pull origin develop
```

Live voice re-check (M2 exit criteria): `python scripts\round_trip_demo.py --execute --repeat --wake-threshold 0.35 --record-seconds 5`

---
**Bottom line for you:** pull `develop`, re-run the M2 re-check in §1 (2 min), note the CoreAudio
volume change in §4 (audit-row format changed), answer the two open questions (§3 blocklist scope,
§6.2 SYSTEM_CTRL inconsistency), then pick up the llama-server manager in §5 whenever M3 unblocks.
