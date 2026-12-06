<#
.SYNOPSIS
    Jarvis — Windows installation script

.DESCRIPTION
    Installs Python dependencies, downloads voice models, and sets up the
    Jarvis assistant for offline voice AI on Windows 10/11.

.NOTES
    Run from the repository root (where pyproject.toml lives).
    Requires: Python 3.11+, Git, Administrator PowerShell for some steps.
#>

param(
    [switch]$DownloadModels,
    [switch]$CreateShortcuts,
    [switch]$InstallService,
    [string]$PythonPath = "python"
)

$ErrorActionPreference = "Stop"

Write-Host "╔══════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║  Jarvis — Privacy-First Offline Voice AI Assistant            ║" -ForegroundColor Cyan
Write-Host "║  Windows Installation Script                                   ║" -ForegroundColor Cyan
Write-Host "╚══════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

function Write-Step($msg) {
    Write-Host "[STEP] $msg" -ForegroundColor Yellow
}

function Write-Success($msg) {
    Write-Host "[OK]   $msg" -ForegroundColor Green
}

function Write-Error($msg) {
    Write-Host "[ERR]  $msg" -ForegroundColor Red
}

function Check-Command($cmd, $name) {
    try {
        $null = & $cmd --version 2>$null
        return $true
    } catch {
        return $false
    }
}

# ---------------------------------------------------------------------------
# Prerequisites check
# ---------------------------------------------------------------------------

Write-Step "Checking prerequisites..."

# Python
if (-not (Check-Command $PythonPath "python")) {
    Write-Error "Python not found at '$PythonPath'. Install Python 3.11+ from python.org"
    exit 1
}
$pyVer = & $PythonPath -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Write-Success "Python $pyVer found at $PythonPath"

# Git
if (-not (Check-Command "git" "git")) {
    Write-Error "Git not found. Install from git-scm.com"
    exit 1
}
Write-Success "Git found"

# uv (fast package manager)
if (-not (Check-Command "uv" "uv")) {
    Write-Step "Installing uv..."
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $env:PATH += ";$env:USERPROFILE\.cargo\bin"
    Write-Success "uv installed"
} else {
    Write-Success "uv found"
}

# ---------------------------------------------------------------------------
# Virtual environment & dependencies
# ---------------------------------------------------------------------------

Write-Step "Setting up virtual environment..."
$venvPath = Join-Path $PSScriptRoot "..\.venv"
if (-not (Test-Path $venvPath)) {
    & $PythonPath -m venv $venvPath
    Write-Success "Virtual environment created at $venvPath"
} else {
    Write-Success "Virtual environment already exists"
}

$pip = Join-Path $venvPath "Scripts\pip.exe"
Write-Step "Installing Python dependencies (this may take a minute)..."
& $pip install -e ".[dev]" --quiet
Write-Success "Dependencies installed"

# ---------------------------------------------------------------------------
# Model downloads (optional)
# ---------------------------------------------------------------------------

if ($DownloadModels) {
    Write-Step "Downloading voice models..."
    $python = Join-Path $venvPath "Scripts\python.exe"
    & $python scripts/download_models.py --preset minimal
    Write-Success "Models downloaded to ~/.jarvis/models/"
}

# ---------------------------------------------------------------------------
# Config file
# ---------------------------------------------------------------------------

Write-Step "Initializing config..."
$python = Join-Path $venvPath "Scripts\python.exe"
& $python -c "
from jarvis.core.config import load_config, get_config_path
cfg = load_config()
print(f'Config ready at {get_config_path()}')
"
Write-Success "Config initialized"

# ---------------------------------------------------------------------------
# Optional: Start menu shortcut
# ---------------------------------------------------------------------------

if ($CreateShortcuts) {
    Write-Step "Creating Start Menu shortcut..."
    $shortcutPath = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Jarvis.lnk"
    $wshell = New-Object -ComObject WScript.Shell
    $shortcut = $wshell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = (Join-Path $venvPath "Scripts\python.exe").Replace("/", "\")
    $shortcut.Arguments = "-m jarvis"
    $shortcut.WorkingDirectory = (Join-Path $PSScriptRoot "..").Replace("/", "\")
    $shortcut.IconLocation = (Join-Path $PSScriptRoot "..\assets\icons\jarvis.ico").Replace("/", "\")
    $shortcut.Save()
    Write-Success "Shortcut created at $shortcutPath"
}

# ---------------------------------------------------------------------------
# Optional: Windows service (run on login)
# ---------------------------------------------------------------------------

if ($InstallService) {
    Write-Step "Registering Windows startup task..."
    $action = New-ScheduledTaskAction -Execute (Join-Path $venvPath "Scripts\python.exe") -Argument "-m jarvis" -WorkingDirectory (Join-Path $PSScriptRoot "..")
    $trigger = New-ScheduledTaskTrigger -AtLogOn
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName "JarvisAssistant" -Action $action -Trigger $trigger -Settings $settings -Force
    Write-Success "Startup task registered (runs on user logon)"
}

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------

Write-Host ""
Write-Host "╔══════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║  Installation complete!                                       ║" -ForegroundColor Cyan
Write-Host "╚══════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""
Write-Host "To run Jarvis:"
Write-Host "  $venvPath\Scripts\activate" -ForegroundColor Gray
Write-Host "  python -m jarvis" -ForegroundColor Gray
Write-Host ""
Write-Host "Or use the Start Menu shortcut (if created)." -ForegroundColor Gray
Write-Host ""
Write-Host "Models location: $env:USERPROFILE\.jarvis\models\" -ForegroundColor Gray
Write-Host "Config location: $env:USERPROFILE\.jarvis\config.yaml" -ForegroundColor Gray
Write-Host ""
