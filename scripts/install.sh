#!/usr/bin/env bash
# Jarvis — macOS/Linux installation script
# Installs Python dependencies, downloads voice models, and sets up the
# Jarvis assistant for offline voice AI.
#
# Run from the repository root (where pyproject.toml lives).
# Requires: Python 3.11+, Git, uv (will be installed if missing).

set -euo pipefail

# Colors
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

step() { echo -e "${YELLOW}[STEP]${NC} $*"; }
ok()   { echo -e "${GREEN}[OK]${NC}   $*"; }
err()  { echo -e "${RED}[ERR]${NC}  $*"; }

have_cmd() { command -v "$1" >/dev/null 2>&1; }

# ---------------------------------------------------------------------------
# Prerequisites check
# ---------------------------------------------------------------------------

echo -e "${CYAN}"
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║  Jarvis — Privacy-First Offline Voice AI Assistant            ║"
echo "║  macOS/Linux Installation Script                              ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

step "Checking prerequisites..."

# Python
PYTHON_CMD="${PYTHON_CMD:-python3}"
if ! have_cmd "$PYTHON_CMD"; then
    err "Python 3 not found. Install Python 3.11+ from python.org or your package manager."
    exit 1
fi
PY_VER=$("$PYTHON_CMD" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
ok "Python $PY_VER found at $(command -v "$PYTHON_CMD")"

# Git
if ! have_cmd git; then
    err "Git not found. Install via your package manager (brew, apt, dnf, pacman)."
    exit 1
fi
ok "Git found"

# uv (fast package manager)
if ! have_cmd uv; then
    step "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
    ok "uv installed"
else
    ok "uv found"
fi

# ---------------------------------------------------------------------------
# Virtual environment & dependencies
# ---------------------------------------------------------------------------

step "Setting up virtual environment..."
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PATH="$REPO_ROOT/.venv"

if [[ ! -d "$VENV_PATH" ]]; then
    "$PYTHON_CMD" -m venv "$VENV_PATH"
    ok "Virtual environment created at $VENV_PATH"
else
    ok "Virtual environment already exists"
fi

PIP="$VENV_PATH/bin/pip"
step "Installing Python dependencies (this may take a minute)..."
"$PIP" install -e ".[dev]" --quiet
ok "Dependencies installed"

# ---------------------------------------------------------------------------
# Model downloads (optional flag: --download-models)
# ---------------------------------------------------------------------------

if [[ "${1:-}" == "--download-models" ]] || [[ "${DOWNLOAD_MODELS:-}" == "1" ]]; then
    step "Downloading voice models..."
    "$VENV_PATH/bin/python" "$REPO_ROOT/scripts/download_models.py" --preset minimal
    ok "Models downloaded to ~/.jarvis/models/"
fi

# ---------------------------------------------------------------------------
# Config file
# ---------------------------------------------------------------------------

step "Initializing config..."
"$VENV_PATH/bin/python" -c "
from jarvis.core.config import load_config, get_config_path
cfg = load_config()
print(f'Config ready at {get_config_path()}')
"
ok "Config initialized"

# ---------------------------------------------------------------------------
# Optional: Desktop entry (Linux only)
# ---------------------------------------------------------------------------

if [[ "$OSTYPE" == "linux-gnu"* ]] && [[ "${CREATE_DESKTOP_ENTRY:-}" == "1" ]]; then
    step "Creating desktop entry..."
    DESKTOP_DIR="$HOME/.local/share/applications"
    mkdir -p "$DESKTOP_DIR"
    cat > "$DESKTOP_DIR/jarvis.desktop" <<EOF
[Desktop Entry]
Name=Jarvis
Comment=Privacy-first offline voice AI assistant
Exec=$VENV_PATH/bin/python -m jarvis
Icon=$REPO_ROOT/assets/icons/jarvis.png
Terminal=false
Type=Application
Categories=Utility;
EOF
    ok "Desktop entry created at $DESKTOP_DIR/jarvis.desktop"
fi

# ---------------------------------------------------------------------------
# Optional: systemd user service (Linux only)
# ---------------------------------------------------------------------------

if [[ "$OSTYPE" == "linux-gnu"* ]] && [[ "${INSTALL_SERVICE:-}" == "1" ]]; then
    step "Installing systemd user service..."
    SYSTEMD_DIR="$HOME/.config/systemd/user"
    mkdir -p "$SYSTEMD_DIR"
    cat > "$SYSTEMD_DIR/jarvis.service" <<EOF
[Unit]
Description=Jarvis Voice Assistant
After=graphical-session.target

[Service]
Type=simple
ExecStart=$VENV_PATH/bin/python -m jarvis
WorkingDirectory=$REPO_ROOT
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
EOF
    systemctl --user daemon-reload
    systemctl --user enable --now jarvis.service
    ok "Systemd user service installed and started"
fi

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------

echo
echo -e "${CYAN}╔══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║  Installation complete!                                       ║${NC}"
echo -e "${CYAN}╚══════════════════════════════════════════════════════════════╝${NC}"
echo
echo "To run Jarvis:"
echo "  source $VENV_PATH/bin/activate"
echo "  python -m jarvis"
echo
echo "Models location: \$HOME/.jarvis/models/"
echo "Config location: \$HOME/.jarvis/config.yaml"
echo
