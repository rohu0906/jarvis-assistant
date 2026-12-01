# Front-End Development Guidelines
## Jarvis — UI/UX Standards for the Desktop Assistant

**Version:** 1.0.0  
**Date:** 2026-10-05

---

## 1. Design Philosophy

Jarvis's UI should feel like **ambient infrastructure** — present when needed, invisible when not. The guiding principles are:

- **Minimal surface area:** Show only what the user needs at the moment of interaction.
- **State clarity:** The user must always know whether Jarvis is idle, listening, processing, or speaking.
- **Non-intrusive:** The overlay must never block active work; it lives at the edge of the screen.
- **Accessible by default:** Every visual element must be keyboard-navigable and meet WCAG 2.1 AA contrast ratios.

---

## 2. Component Inventory

| Component | Technology | Description |
|---|---|---|
| System Tray Icon | `pystray` + `Pillow` | Ambient state indicator; right-click for menu |
| Voice Overlay | `Dear PyGui` | Semi-transparent floating panel showing transcript + response |
| Settings Panel | `Dear PyGui` | Full-screen settings window; tabbed layout |
| Notification Toast | `plyer` (cross-platform) | Non-modal feedback for completed tasks |
| Model Download Progress | `Dear PyGui` progress bar | First-run wizard for model downloads |

---

## 3. Visual Design Tokens

Define all visual constants in `src/ui/theme.py` so the entire UI can be re-themed by editing one file.

```python
# src/ui/theme.py

COLORS = {
    # Background
    "bg_primary":       (18, 18, 24, 240),   # RGBA — near-black, semi-transparent overlay
    "bg_secondary":     (30, 30, 40, 255),   # Panel background
    "bg_input":         (40, 40, 55, 255),

    # State indicator colors
    "state_idle":       (100, 100, 120, 255), # Grey
    "state_listening":  (50,  140, 255, 255), # Blue
    "state_processing": (255, 190,  50, 255), # Amber
    "state_speaking":   (50,  220, 130, 255), # Green
    "state_error":      (220,  70,  70, 255), # Red

    # Text
    "text_primary":     (230, 230, 240, 255),
    "text_secondary":   (150, 150, 165, 255),
    "text_accent":      (100, 180, 255, 255),

    # WCAG AA compliant: text_primary on bg_primary contrast ratio ≈ 9.8:1 ✓
}

FONTS = {
    "body":     ("Inter", 14),   # Bundled as assets/fonts/Inter-Regular.ttf
    "mono":     ("JetBrains Mono", 13),  # For transcripts
    "heading":  ("Inter", 18),
}

SPACING = {
    "xs": 4,
    "sm": 8,
    "md": 16,
    "lg": 24,
    "xl": 40,
}

BORDER_RADIUS = 8      # pixels, applied uniformly
OVERLAY_OPACITY = 0.92 # default; user-adjustable in settings
```

Both Inter and JetBrains Mono are licensed under OFL (SIL Open Font License) and are bundled in `assets/fonts/`.

---

## 4. System Tray Icon

The tray icon communicates state through color-coded icons generated at runtime.

```python
# src/ui/tray.py
from PIL import Image, ImageDraw
import pystray
from jarvis.ui.theme import COLORS

def _make_icon(state: str) -> Image.Image:
    """Generate a 64×64 RGBA icon for the given state."""
    color = COLORS[f"state_{state}"]
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Outer ring
    draw.ellipse([4, 4, 60, 60], outline=color, width=4)
    # Inner fill for active states
    if state != "idle":
        draw.ellipse([16, 16, 48, 48], fill=color)
    return img

def build_tray(on_settings, on_quit):
    icon = pystray.Icon(
        name="jarvis",
        icon=_make_icon("idle"),
        title="Jarvis — Idle",
        menu=pystray.Menu(
            pystray.MenuItem("Settings", on_settings),
            pystray.MenuItem("Quit", on_quit),
        )
    )
    return icon
```

State transitions are triggered by the core engine calling `tray.icon = _make_icon(new_state)`.

---

## 5. Voice Overlay Panel

The overlay is a frameless, always-on-top, semi-transparent window anchored to the bottom-right corner of the primary display.

### Layout

```
┌────────────────────────────────────────────────────┐
│  ● LISTENING                              [×] [⚙]  │  ← 32px header
├────────────────────────────────────────────────────┤
│  You said:                                          │
│  "Open Visual Studio Code and search for config"   │  ← transcript (mono font)
├────────────────────────────────────────────────────┤
│  Jarvis:                                            │
│  Opening Visual Studio Code…                       │  ← response (body font)
│  Found 3 config files. Showing results.            │
└────────────────────────────────────────────────────┘
   Width: 420px  |  Height: auto (min 120px, max 320px)
```

### Implementation

```python
# src/ui/overlay.py
import dearpygui.dearpygui as dpg
from jarvis.ui.theme import COLORS, FONTS, SPACING, BORDER_RADIUS

def build_overlay():
    dpg.create_context()
    dpg.create_viewport(
        title="Jarvis",
        width=420,
        height=200,
        decorated=False,        # no title bar
        always_on_top=True,
        transparent=True,       # composited transparency
        resizable=False,
    )
    dpg.setup_dearpygui()

    with dpg.window(tag="overlay_win", no_title_bar=True,
                    no_resize=True, no_move=False):
        dpg.add_text("● IDLE", tag="state_label",
                     color=COLORS["state_idle"])
        dpg.add_separator()
        dpg.add_text("", tag="transcript_label", wrap=400,
                     color=COLORS["text_secondary"])
        dpg.add_text("", tag="response_label", wrap=400,
                     color=COLORS["text_primary"])

    _position_overlay_bottom_right()
    dpg.show_viewport()
    return dpg

def update_overlay(state: str, transcript: str = "", response: str = ""):
    label_map = {
        "idle":       "● IDLE",
        "listening":  "● LISTENING",
        "processing": "● PROCESSING",
        "speaking":   "● SPEAKING",
    }
    dpg.set_value("state_label", label_map.get(state, state.upper()))
    dpg.configure_item("state_label", color=COLORS[f"state_{state}"])
    dpg.set_value("transcript_label", f"You said:\n{transcript}" if transcript else "")
    dpg.set_value("response_label", f"Jarvis:\n{response}" if response else "")
```

---

## 6. Settings Panel

The Settings Panel is a separate modal window launched from the tray menu. It is built with Dear PyGui's tab bar.

### Tab Structure

| Tab | Settings |
|---|---|
| **General** | Wake word on/off, hotkey, language, startup behavior |
| **Voice** | STT model selection, TTS voice, speed, pitch |
| **LLM** | Model path, context length, temperature, system prompt |
| **Appearance** | Theme color, overlay opacity, position (corners) |
| **Security** | Command blocklist editor, plugin allowlist |
| **About** | Version, license info, model checksums |

### Persistence

All settings write to `~/.jarvis/config.yaml` on every change using debounced I/O (500 ms delay to batch rapid slider adjustments):

```python
import threading
from ruamel.yaml import YAML

_save_timer: threading.Timer | None = None

def schedule_save(config: dict):
    global _save_timer
    if _save_timer:
        _save_timer.cancel()
    _save_timer = threading.Timer(0.5, _flush_config, args=[config])
    _save_timer.start()

def _flush_config(config: dict):
    yaml = YAML()
    yaml.default_flow_style = False
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(config, f)
```

---

## 7. Accessibility Requirements

| Requirement | Implementation |
|---|---|
| Keyboard navigation | Every Dear PyGui widget must have a `tab_stop=True` and logical tab order set via `dpg.set_primary_window` ordering |
| Focus indicator | Custom theme sets `frame_border_size=2` and uses `text_accent` color for focused elements |
| Contrast ratio | All text/background pairs must meet ≥4.5:1 (AA). Verify with the `wcag-contrast-checker` CLI tool |
| Screen reader | Dear PyGui has limited accessibility tree support; provide a `--headless` mode that reads responses via TTS only, bypassing the GUI entirely |
| Font size | Minimum 13px; user-configurable via Settings → Appearance |
| Color-blind safe states | State labels always include a text label (not color alone) per WCAG 1.4.1 |

```bash
pip install wcag-contrast-checker==1.1.0
# Run contrast check against theme.py:
python -m wcag_contrast_checker --fg "230,230,240" --bg "18,18,24"
# Output: ratio=9.81 — PASSES AA and AAA ✓
```

---

## 8. Responsive Behavior

| Screen Resolution | Overlay Behavior |
|---|---|
| < 1280×720 | Overlay width 360px; font size reduced to 12px |
| 1280×720 – 1920×1080 | Default: 420px wide, bottom-right |
| > 1920×1080 (HiDPI) | Scale factor auto-detected via DPI query; UI scaled ×1.5 or ×2.0 |

DPI detection:

```python
import ctypes, platform

def get_scale_factor() -> float:
    if platform.system() == "Windows":
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
        ctypes.windll.user32.ReleaseDC(0, hdc)
        return dpi / 96.0
    return 1.0  # macOS/Linux: handled by OS compositor
```

---

## 9. Animation & Feedback

| Event | Animation |
|---|---|
| Transition to LISTENING | State label color fade (100 ms) + subtle pulse on tray icon |
| Processing | Animated ellipsis `…` appended to response label (updated every 400 ms) |
| Response streaming | Characters appear progressively as TTS tokens arrive |
| Error | Red flash on state label for 1 second, then returns to idle |

Animations use Dear PyGui's `dpg.set_value` called from a dedicated UI-update thread; the core pipeline runs on a separate worker thread. Use `threading.Event` flags to communicate state changes safely.

---

## 10. File & Asset Structure

```
src/
  ui/
    __init__.py
    overlay.py       # Voice overlay window
    settings.py      # Settings panel
    tray.py          # System tray icon
    theme.py         # Design tokens (colors, fonts, spacing)
    widgets/
      blocklist_editor.py
      model_selector.py
      hotkey_recorder.py

assets/
  fonts/
    Inter-Regular.ttf
    Inter-SemiBold.ttf
    JetBrainsMono-Regular.ttf
  icons/
    jarvis_idle.png
    jarvis_listening.png
    jarvis_processing.png
    jarvis_speaking.png
    jarvis_error.png
  sounds/
    activation.wav     # Short chime on wake-word detection (optional, user-disableable)
```

---

## Key Takeaways

- All visual constants live in `theme.py`; changing them cascades the entire UI without hunting through widget code.
- State is communicated through both color and text label to satisfy WCAG 1.4.1 (no color alone).
- The overlay is frameless, semi-transparent, and non-modal so it never blocks the user's workflow.
- A `--headless` mode (TTS-only, no GUI) ensures accessibility for screen-reader users and server deployments.
- Settings persist to `~/.jarvis/config.yaml` with debounced writes to prevent I/O thrashing during slider adjustments.
- DPI awareness is handled per-platform to keep the UI sharp on HiDPI/Retina displays.
