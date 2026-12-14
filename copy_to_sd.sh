#!/usr/bin/env bash
# Mount the SD card on the ESP32 and copy a local file to it.
# Usage: ./copy_to_sd.sh <local-file> [remote-name] [port]
# remote-name may be a path under /sd (e.g. weather/main.py).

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

case "$REMOTE_NAME" in
  /sd/*) REMOTE_PATH="$REMOTE_NAME" ;;
  *) REMOTE_PATH="/sd/$REMOTE_NAME" ;;
esac

uvx mpremote connect "$PORT" exec "
import os
try:
    import hw
    print('mounted', hw.mount_sd(), hw.sd_is_mounted())
except Exception as e:
    # fallback for older setups without hw.py
    from machine import SDCard
    try:
        sd = SDCard(slot=2, sck=48, mosi=47, miso=41, cs=42)
    except Exception:
        from machine import Pin, SPI
        try:
            bus = SPI.Bus(host=2, sck=48, mosi=47, miso=41)
            sd = SDCard(spi_bus=bus, cs=42)
        except Exception:
            sd = SDCard(slot=2, sck=Pin(48), mosi=Pin(47), miso=Pin(41), cs=Pin(42))
    try:
        os.mkdir('/sd')
    except Exception:
        pass
    try:
        os.mount(sd, '/sd')
    except Exception:
        pass
    print('SD mounted (fallback)')
# ensure parent dir exists
path = '$REMOTE_PATH'
parent = path.rsplit('/', 1)[0]
if parent and parent != '/sd':
    parts = parent.split('/')
    cur = ''
    for p in parts:
        if not p:
            continue
        cur += '/' + p
        try:
            os.mkdir(cur)
        except Exception:
            pass
" fs cp "$LOCAL" ":$REMOTE_PATH"

echo "Copied $LOCAL -> $REMOTE_PATH"
