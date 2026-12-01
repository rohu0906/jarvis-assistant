import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

fig, ax = plt.subplots(figsize=(18, 22))
ax.set_xlim(0, 18)
ax.set_ylim(0, 22)
ax.axis('off')
fig.patch.set_facecolor('#0f0f18')
ax.set_facecolor('#0f0f18')

# ── Color palette ────────────────────────────────────────────────────────────
C = {
    'layer_ui':    '#1a1a2e',
    'layer_voice': '#16213e',
    'layer_parse': '#0f3460',
    'layer_exec':  '#1a1a2e',
    'layer_llm':   '#0d2137',
    'layer_db':    '#12172b',
    'border_ui':   '#6c63ff',
    'border_voice':'#00b4d8',
    'border_parse':'#48cae4',
    'border_exec': '#f77f00',
    'border_llm':  '#9d4edd',
    'border_db':   '#52b788',
    'box':         '#1e2a45',
    'box_hi':      '#253355',
    'arrow':       '#90e0ef',
    'arrow_data':  '#f4d35e',
    'text_main':   '#e0e0f0',
    'text_dim':    '#8888aa',
    'text_label':  '#ffffff',
    'tag_stt':     '#00b4d8',
    'tag_tts':     '#48cae4',
    'tag_llm':     '#9d4edd',
    'tag_sec':     '#f77f00',
    'tag_db':      '#52b788',
}

def layer(ax, x, y, w, h, color, border, label, label_color):
    """Draw a layer band with rounded corners and a title."""
    box = FancyBboxPatch((x, y), w, h,
        boxstyle="round,pad=0.15",
        linewidth=2, edgecolor=border,
        facecolor=color, zorder=1)
    ax.add_patch(box)
    ax.text(x + w/2, y + h - 0.32, label,
        ha='center', va='top', fontsize=11, fontweight='bold',
        color=label_color, zorder=5)

def box(ax, x, y, w, h, color, border, lines, fontsize=9.5):
    """Draw a component box with multi-line label."""
    b = FancyBboxPatch((x, y), w, h,
        boxstyle="round,pad=0.1",
        linewidth=1.5, edgecolor=border,
        facecolor=color, zorder=3)
    ax.add_patch(b)
    text = '\n'.join(lines)
    ax.text(x + w/2, y + h/2, text,
        ha='center', va='center', fontsize=fontsize,
        color=C['text_main'], zorder=5,
        linespacing=1.4)

def arrow(ax, x1, y1, x2, y2, color=None, label='', lw=1.8):
    color = color or C['arrow']
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
        arrowprops=dict(arrowstyle='->', color=color, lw=lw),
        zorder=6)
    if label:
        mx, my = (x1+x2)/2, (y1+y2)/2
        ax.text(mx+0.08, my, label, fontsize=7.5, color=C['arrow_data'],
            va='center', zorder=7)

# ═══════════════════════════════════════════════════════════════
# LAYER 1 — USER INTERFACE  (y: 19.5 – 21.8)
# ═══════════════════════════════════════════════════════════════
layer(ax, 0.3, 19.5, 17.4, 2.1, C['layer_ui'], C['border_ui'],
      'USER INTERFACE LAYER', C['border_ui'])
box(ax, 0.7,  19.85, 4.2, 1.35, C['box_hi'], C['border_ui'],
    ['System Tray Icon', '(pystray + Pillow)', 'Idle / Listen / Process'])
box(ax, 6.1,  19.85, 5.6, 1.35, C['box_hi'], C['border_ui'],
    ['GUI Overlay', '(Dear PyGui)', 'Transcript + Response'])
box(ax, 12.7, 19.85, 4.6, 1.35, C['box_hi'], C['border_ui'],
    ['Settings Panel', '(Dear PyGui)', 'config.yaml'])

# ═══════════════════════════════════════════════════════════════
# LAYER 2 — VOICE INTERFACE  (y: 13.8 – 19.1)
# ═══════════════════════════════════════════════════════════════
layer(ax, 0.3, 13.8, 17.4, 5.1, C['layer_voice'], C['border_voice'],
      'VOICE INTERFACE MODULE', C['border_voice'])

box(ax, 0.7,  15.2, 3.8, 2.6, C['box'], C['border_voice'],
    ['Audio Capture', 'sounddevice', '16 kHz mono PCM'])
box(ax, 5.2,  15.2, 3.8, 2.6, C['box'], C['tag_stt'],
    ['Wake-Word Detection', 'OpenWakeWord', '"Hey Jarvis" < 500 ms'])
box(ax, 9.7,  15.2, 3.8, 2.6, C['box'], C['tag_stt'],
    ['Speech-to-Text', 'faster-whisper', 'small / int8 model'])
box(ax, 13.5, 14.05, 3.8, 2.6, C['box'], C['tag_tts'],
    ['Text-to-Speech', 'Piper TTS', 'ONNX neural voice'])

# VAD note
ax.text(2.6, 14.95, 'Silero VAD\n(end-of-utterance)', ha='center', va='top',
        fontsize=8, color=C['text_dim'], style='italic', zorder=5)

# ═══════════════════════════════════════════════════════════════
# LAYER 3 — COMMAND PARSER  (y: 9.5 – 13.4)
# ═══════════════════════════════════════════════════════════════
layer(ax, 0.3, 9.5, 17.4, 3.7, C['layer_parse'], C['border_parse'],
      'COMMAND PARSER MODULE', C['border_parse'])

box(ax, 0.7,  10.05, 16.6, 2.0, C['box_hi'], C['border_parse'],
    ['Intent Classifier  —  spaCy NER  +  sentence-transformers (semantic similarity)  +  rule-based regex patterns',
     'Entity Extractor: app names · file paths · time expressions · system targets'])

# Intent type tags
tags = ['OPEN_APP', 'SEARCH_FILES', 'SYSTEM_CTRL', 'LLM_QUERY', 'PLUGIN']
cols = [C['border_voice'], C['tag_stt'], C['tag_sec'], C['tag_llm'], C['border_db']]
for i, (t, c) in enumerate(zip(tags, cols)):
    tx = 1.5 + i * 3.3
    b = FancyBboxPatch((tx, 9.6), 2.6, 0.38,
        boxstyle="round,pad=0.05", linewidth=1,
        edgecolor=c, facecolor=c+'33', zorder=4)
    ax.add_patch(b)
    ax.text(tx+1.3, 9.79, t, ha='center', va='center',
            fontsize=8, color=c, fontweight='bold', zorder=5)

# ═══════════════════════════════════════════════════════════════
# LAYER 4 — EXECUTION ENGINE  (y: 4.8 – 9.1)
# ═══════════════════════════════════════════════════════════════
layer(ax, 0.3, 4.8, 17.4, 4.1, C['layer_exec'], C['border_exec'],
      'EXECUTION ENGINE MODULE', C['border_exec'])

box(ax, 0.7,  5.85, 3.6, 2.4, C['box'], C['border_exec'],
    ['System Control', 'App launch (xdg/open/', 'ShellExecute)', 'Volume · Brightness'])
box(ax, 5.0,  5.85, 3.6, 2.4, C['box'], C['border_exec'],
    ['File Search', 'os.walk + rapidfuzz', 'Top-5 results'])
box(ax, 9.3,  5.85, 3.6, 2.4, C['box'], C['tag_llm'],
    ['Local LLM', 'llama-cpp-python', 'Phi-3-mini Q4_K_M', '127.0.0.1:8080'])
box(ax, 13.5, 5.85, 3.8, 2.4, C['box'], C['tag_sec'],
    ['Security Sandbox', 'Blocklist check', 'Path sanitisation', 'subprocess (no root)'])

# Audit arrow annotation
ax.text(9.0, 5.55, '⬇  Audit log → SQLite on every execution',
        ha='center', fontsize=8, color=C['tag_db'], zorder=5)

# ═══════════════════════════════════════════════════════════════
# LAYER 5 — PERSISTENCE  (y: 0.5 – 4.4)
# ═══════════════════════════════════════════════════════════════
layer(ax, 0.3, 0.5, 17.4, 3.7, C['layer_db'], C['border_db'],
      'PERSISTENCE LAYER', C['border_db'])

box(ax, 0.7,  1.0, 7.5, 2.7, C['box_hi'], C['border_db'],
    ['SQLite  (~/.jarvis/jarvis.db)',
     'commands · audit_log · conversation_history',
     'plugin_state · model_registry',
     'WAL mode · foreign keys · row_factory'])
box(ax, 9.5,  1.0, 4.8, 2.7, C['box'], C['border_db'],
    ['config.yaml', '(~/.jarvis/config.yaml)',
     'voice · stt · tts · llm',
     'security · ui · system'])
box(ax, 14.5, 1.0, 2.9, 2.7, C['box'], C['border_db'],
    ['Model Cache', 'SHA-256', 'checksums', 'model_registry'])

# ═══════════════════════════════════════════════════════════════
# ARROWS — vertical flow
# ═══════════════════════════════════════════════════════════════
# UI → Voice
arrow(ax, 9.0, 19.5, 9.0, 18.9, C['border_ui'])
# Audio Capture → Wake Word
arrow(ax, 4.5, 16.5, 5.2, 16.5, C['border_voice'], 'PCM bytes')
# Wake Word → STT
arrow(ax, 9.0, 16.5, 9.7, 16.5, C['border_voice'], 'triggered')
# STT → Parser
arrow(ax, 11.6, 15.2, 11.6, 13.4, C['tag_stt'], 'transcript')
# TTS ← Response
arrow(ax, 9.0, 13.8, 13.5, 15.65, C['tag_tts'], 'response text')
# Parser → Execution
arrow(ax, 9.0, 9.5, 9.0, 9.1, C['border_parse'], 'intent+entities')
# Execution → Persistence
arrow(ax, 5.0, 4.8, 5.0, 4.4, C['border_exec'])
arrow(ax, 11.1, 4.8, 11.1, 4.4, C['tag_llm'])
# TTS → Audio out (loop back)
ax.annotate('', xy=(17.2, 16.5), xytext=(17.3, 14.5),
    arrowprops=dict(arrowstyle='->', color=C['tag_tts'], lw=1.8,
                    connectionstyle='arc3,rad=-0.3'), zorder=6)
ax.text(17.5, 15.5, 'Audio\nout', ha='left', va='center',
        fontsize=8, color=C['tag_tts'], zorder=7)

# ═══════════════════════════════════════════════════════════════
# LEGEND
# ═══════════════════════════════════════════════════════════════
legend_items = [
    (C['border_ui'],    'UI Layer'),
    (C['border_voice'], 'Voice / Audio'),
    (C['tag_stt'],      'STT Engine'),
    (C['tag_tts'],      'TTS Engine'),
    (C['border_parse'], 'Command Parser'),
    (C['border_exec'],  'Execution Engine'),
    (C['tag_llm'],      'Local LLM'),
    (C['tag_sec'],      'Security'),
    (C['border_db'],    'Persistence'),
]
for i, (c, lbl) in enumerate(legend_items):
    bx = 0.6 + i * 1.9
    patch = FancyBboxPatch((bx, 0.08), 1.65, 0.32,
        boxstyle="round,pad=0.04", linewidth=1,
        edgecolor=c, facecolor=c+'22', zorder=8)
    ax.add_patch(patch)
    ax.text(bx + 0.825, 0.24, lbl, ha='center', va='center',
            fontsize=7.2, color=c, fontweight='bold', zorder=9)

# Title
ax.text(9.0, 21.72, 'JARVIS  —  High-Level Architecture',
        ha='center', va='center', fontsize=16, fontweight='bold',
        color=C['text_label'], zorder=10)
ax.text(9.0, 21.42, 'Privacy-First · Fully Offline · Open-Source',
        ha='center', va='center', fontsize=9,
        color=C['text_dim'], zorder=10)

plt.tight_layout(pad=0)
plt.savefig('/sessions/relaxed-youthful-newton/mnt/outputs/architecture.png',
            dpi=150, bbox_inches='tight',
            facecolor=fig.get_facecolor())
print("saved")
