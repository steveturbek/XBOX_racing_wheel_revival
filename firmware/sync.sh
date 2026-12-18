#!/bin/sh
# Copy the firmware from this repo to the Pico's CIRCUITPY drive.
# code.py restarts by itself after copying; boot.py changes need an unplug/replug.
set -e
DRIVE=/Volumes/CIRCUITPY
HERE="$(cd "$(dirname "$0")" && pwd)"

if [ ! -d "$DRIVE" ]; then
  echo "CIRCUITPY drive not found. Is the Pico plugged in?"
  exit 1
fi

# -X skips macOS extended attributes, so no ._ files land on the drive
cp -X "$HERE/boot.py" "$HERE/code.py" "$DRIVE/"
sync
echo "Copied boot.py and code.py to $DRIVE"
