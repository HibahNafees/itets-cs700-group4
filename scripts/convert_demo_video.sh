#!/usr/bin/env bash
# Converts the Playwright recording (WebM) to docs/demo/itets_demo.mp4 (H.264, 1440x900) and checks it is under 50 MB.
set -euo pipefail
cd "$(dirname "$0")/.."
IN=test-results/demo-raw/itets_demo.webm
OUT=docs/demo/itets_demo.mp4
[[ -f "$IN" ]] || { echo "missing $IN: run npm run demo-video" >&2; exit 1; }
mkdir -p docs/demo
ffmpeg -y -loglevel error -i "$IN" -vf "scale=1440:900" -c:v libx264 -preset slow -crf 26 \
  -pix_fmt yuv420p -r 25 -movflags +faststart -an "$OUT"
bytes=$(stat -c %s "$OUT")
secs=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")
dims=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$OUT")
echo "$OUT: ${dims}, ${secs%.*} s, $((bytes / 1024 / 1024)) MB"
(( bytes < 50 * 1024 * 1024 )) || { echo "video is over 50 MB" >&2; exit 1; }
