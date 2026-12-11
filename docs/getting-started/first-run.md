# First Run

Once installation is complete, launch Jarvis:

```bash
python -m jarvis
```

You should see:

1. **A system tray icon** appear (pystray) — click it to open the settings panel or quit.
2. **The overlay window** (dearpygui) — a small, always-on-top panel showing live status (idle, listening, processing, speaking).
3. **A TTS greeting** — "Jarvis is ready. Say the wake word to begin."

## Wake-word

By default the wake word is **"Hey Jarvis"**. You can change it in `~/.jarvis/config.yaml`:

```yaml
voice:
  wakeword: "hey_jarvis"   # must match a pre-trained openwakeword model
```

Available openwakeword models: `hey_jarvis`, `hey_mycroft`, `alexa`, `optime`, `picovoice`.

## First command

After the wake word, speak naturally. Examples:

| You say | What Jarvis does |
|---|---|
| "Open the file report.pdf" | Resolves `report.pdf` via NER and opens it with the OS default app |
| "What is the capital of France?" | LLM conversational response + TTS |
| "Run `git status`" | Executes in a sandboxed subprocess, reads back the output |
| "Remind me to check email at 5 pm" | Scheduled reminder (planned, M5) |

## Configuration

Edit `~/.jarvis/config.yaml` to tune behaviour. Key sections:

- `voice` — wake word, STT language, VAD sensitivity
- `tts` — Piper voice model, volume
- `llm` — model path, temperature, context length
- `security` — blocked command patterns, sandbox timeout
- `ui` — overlay position, theme

Changes are hot-reloaded after a 500 ms debounce; no restart needed.
