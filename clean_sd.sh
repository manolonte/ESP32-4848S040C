#!/usr/bin/env bash
# Delete all files/directories from the SD card mounted on the ESP32.
# Usage: ./clean_sd.sh --yes [port]

set -euo pipefail

CONFIRM="${1:-}"
PORT="${2:-/dev/ttyUSB0}"

if [[ "$CONFIRM" != "--yes" ]]; then
  echo "This will DELETE ALL contents of the SD card on the device." >&2
  echo "Usage: $0 --yes [port]" >&2
  exit 2
fi

uvx mpremote connect "$PORT" exec "
import os
from machine import Pin, SDCard

def rm(path):
    # Recursively delete file/dir
    try:
        mode = os.stat(path)[0]
    except Exception:
        return
    is_dir = (mode & 0x4000) != 0
    if not is_dir:
        os.remove(path)
        print('del file', path)
        return
    # directory
    try:
        children = list(os.ilistdir(path))
    except Exception as e:
        print('list error', path, e)
        children = []
    for ent in children:
        name = ent[0]
        child = path + '/' + name
        rm(child)
    # don't remove the mount root itself
    if path != '/sd':
        os.rmdir(path)
        print('del dir ', path)

sd = SDCard(slot=2, sck=Pin(48), mosi=Pin(47), miso=Pin(41), cs=Pin(42))
try:
    os.mkdir('/sd')
except Exception:
    pass
try:
    os.mount(sd, '/sd')
except Exception:
    pass

# delete children of /sd
for ent in os.ilistdir('/sd'):
    name = ent[0]
    rm('/sd/' + name)

print('SD card cleaned')
"
