#!/usr/bin/env bash
# Download the Audio8-Persian-TTS repo (ard9) into vendor/ so it ships inside the zip.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/vendor/Audio8-Persian-TTS"
if [ -d "$DEST/.git" ] || [ -f "$DEST/README.md" ]; then
  echo "audio8 already present"; exit 0
fi
mkdir -p "$ROOT/vendor"
git clone --depth 1 https://github.com/ard9/Audio8-Persian-TTS "$DEST"
rm -rf "$DEST/.git"
echo "audio8 fetched"
