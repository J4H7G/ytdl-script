#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"

# Install deno if not already available (needed by yt-dlp for YouTube JS)
if ! command -v deno &>/dev/null; then
    echo "Installing deno..."
    curl -fsSL https://deno.land/install.sh | sh
    export PATH="$HOME/.deno/bin:$PATH"
fi

if [ ! -f "$VENV_DIR/bin/activate" ]; then
    echo "Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
    # shellcheck disable=SC1091
    source "$VENV_DIR/bin/activate"
    echo "Installing dependencies..."
    pip install -r "$SCRIPT_DIR/requirements.txt"
else
    # shellcheck disable=SC1091
    source "$VENV_DIR/bin/activate"
fi

echo "Starting YouTube Downloader..."
streamlit run "$SCRIPT_DIR/ytdl-streamlit.py"
