#!/usr/bin/env bash
# ==============================================================================
# Helicopter SatCom Benchmark — Linux Launcher & Standalone Builder
# Supports two modes on Linux:
#   1. ./run_linux.sh          -> Runs with system Python3 inside an auto-created .venv
#   2. ./run_linux.sh --build  -> Builds a self-contained Linux binary (.tar.gz) via PyInstaller
# ==============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# If pre-built standalone binary exists in current folder, run it directly
if [ -x "$SCRIPT_DIR/HelicopterSatComBench" ] && [ "$1" != "--build" ] && [ "$1" != "--venv" ]; then
    exec "$SCRIPT_DIR/HelicopterSatComBench" "$@"
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "[!] python3 n'est pas installé. Installez-le avec: sudo apt update && sudo apt install -y python3 python3-venv python3-pip iperf3"
    exit 1
fi

if ! command -v iperf3 >/dev/null 2>&1; then
    echo "[i] Note: 'iperf3' système non détecté (sudo apt install iperf3). Le moteur utilisera automatiquement le fallback Pure Python si besoin."
fi

VENV_DIR="$SCRIPT_DIR/.venv_linux"
if [ ! -d "$VENV_DIR" ]; then
    echo "[*] Création de l'environnement virtuel Linux ($VENV_DIR)..."
    python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/pip" install --upgrade pip
    "$VENV_DIR/bin/pip" install -r "$SCRIPT_DIR/requirements.txt"
fi

if [ "$1" = "--build" ]; then
    shift
    echo "[*] Génération du livrable binaire autonome Linux (.tar.gz)..."
    exec "$VENV_DIR/bin/python" "$SCRIPT_DIR/build_standalone.py" "$@"
else
    exec "$VENV_DIR/bin/python" "$SCRIPT_DIR/main.py" "$@"
fi
