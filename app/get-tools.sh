#!/bin/bash
# First-run setup without Homebrew: downloads standalone ffmpeg, ffprobe and yt-dlp
# into ~/Library/Application Support/Shotgrab/bin. Skips any tool already on PATH.
set -e
B="$HOME/Library/Application Support/Shotgrab/bin"
mkdir -p "$B"; cd "$B"
if ! command -v yt-dlp >/dev/null; then
  curl -fsSL -o yt-dlp.tmp https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_macos
  chmod +x yt-dlp.tmp && mv yt-dlp.tmp yt-dlp
fi
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  A=$([ "$(uname -m)" = arm64 ] && echo arm64 || echo amd64)
  get() { curl -fsSL --retry 3 --retry-all-errors -o "$1.zip" "$2/$1.zip"; }
  # "latest" only redirects for ffmpeg; ffprobe of the same build sits next to it.
  # If that build is missing a file, fall back to a known-good 9.1 build.
  L=$(curl -fsSIL --retry 3 -o /dev/null -w '%{url_effective}' "https://ffmpeg.martin-riedl.de/redirect/latest/macos/$A/release/ffmpeg.zip" || true)
  K="https://ffmpeg.martin-riedl.de/download/macos/$A/$([ $A = arm64 ] && echo 1795207104_9.1 || echo 1795212433_9.1)"
  { [ -n "$L" ] && get ffmpeg "${L%/*}" && get ffprobe "${L%/*}"; } || { get ffmpeg "$K" && get ffprobe "$K"; }
  ditto -x -k ffmpeg.zip . && ditto -x -k ffprobe.zip . && rm -f ffmpeg.zip ffprobe.zip
  chmod +x ffmpeg ffprobe
fi
./ffmpeg -version >/dev/null 2>&1 || command -v ffmpeg >/dev/null
