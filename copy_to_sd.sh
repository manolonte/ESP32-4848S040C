#!/usr/bin/env bash
# Mount the SD card on the ESP32 and copy a local file to it.
# Usage: ./copy_to_sd.sh <local-file> [remote-name] [port]

set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <local-file> [remote-name] [port]" >&2
  exit 1
fi

LOCAL="$1"
REMOTE_NAME="${2:-$(basename "$LOCAL")}"
PORT="${3:-/dev/ttyUSB0}"

if [[ ! -f "$LOCAL" ]]; then
  echo "Local file not found: $LOCAL" >&2
  exit 1
fi

uvx mpremote connect "$PORT" exec "
import os
from machine import Pin, SDCard
sd = SDCard(slot=2, sck=Pin(48), mosi=Pin(47), miso=Pin(41), cs=Pin(42))
try:
    os.mkdir('/sd')
except Exception:
    pass
try:
    os.mount(sd, '/sd')
except Exception:
    pass
print('SD mounted')
" fs cp "$LOCAL" ":/sd/$REMOTE_NAME"

echo "Copied $LOCAL -> /sd/$REMOTE_NAME"
