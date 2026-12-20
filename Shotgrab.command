#!/bin/bash
# Double-click to start Shotgrab. Leave the Terminal window open while you use it.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PORT=8765

# Already running? Just open it.
if curl -s "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
  open "http://127.0.0.1:$PORT/"; exit 0
fi

if ! command -v brew >/dev/null 2>&1; then
  echo "Shotgrab needs Homebrew (one-time). Opening brew.sh, paste the install line it shows into Terminal, then double-click Shotgrab again."
  open "https://brew.sh"; read -n 1 -s -r -p "Press any key to close."; exit 1
fi

need=()
command -v ffmpeg  >/dev/null 2>&1 || need+=(ffmpeg)
command -v yt-dlp  >/dev/null 2>&1 || need+=(yt-dlp)
python3 -c "import sys" >/dev/null 2>&1 || need+=(python)
if [ ${#need[@]} -gt 0 ]; then
  echo "First run: installing ${need[*]} (a few minutes, one time only)..."
  brew install "${need[@]}" || { read -n 1 -s -r -p "Install failed. Press any key to close."; exit 1; }
fi

# YouTube and Instagram change often; keep yt-dlp fresh (checked at most once a week, in the background).
STAMP="$HOME/Library/Caches/Shotgrab/.ytdlp-updated"
mkdir -p "$(dirname "$STAMP")"
if [ ! -f "$STAMP" ] || [ -n "$(find "$STAMP" -mtime +6 2>/dev/null)" ]; then
  (brew upgrade yt-dlp >/dev/null 2>&1; touch "$STAMP") &
fi

exec python3 server.py
