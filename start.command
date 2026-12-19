#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v ffmpeg >/dev/null || ! command -v python3.12 >/dev/null; then
 echo "Benötigt Python 3.12 und FFmpeg. Mit Homebrew installieren: brew install python@3.12 ffmpeg"
 exit 1
fi
if [ ! -x .venv/bin/motionlib ] || [ pyproject.toml -nt .venv/bin/motionlib ]; then
 python3.12 -m venv .venv
 .venv/bin/python -m pip install -e .
fi
exec "$(dirname "$0")/studio" "$@"
