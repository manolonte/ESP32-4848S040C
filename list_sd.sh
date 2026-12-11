#!/usr/bin/env bash
# Mount the SD card on the ESP32 and list its contents.
# Usage: ./list_sd.sh [remote-path] [port]

set -euo pipefail

REMOTE_PATH="${1:-/sd}"
PORT="${2:-/dev/ttyUSB0}"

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
path = '${REMOTE_PATH}'
print('Listing:', path)
count = 0
try:
    it = os.ilistdir(path)
except Exception as e:
    print('Error:', e)
    raise SystemExit(1)
while True:
    try:
        ent = next(it)
    except StopIteration:
        break
    except Exception as e:
        print('iter error:', e)
        break
    name = ent[0]
    typ = ent[1] if len(ent) > 1 else 0
    kind = 'dir ' if typ == 0x4000 else 'file'
    try:
        print(kind, name)
    except Exception:
        try:
            print(kind, name.encode('utf-8', 'replace'))
        except Exception:
            print(kind, '<unprintable-name>')
    count += 1
print('total:', count)
"
