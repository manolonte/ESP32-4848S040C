#!/usr/bin/env bash
# Connect to the ESP32 (MicroPython REPL) over USB serial using C-Kermit.
# Usage: ./connect-esp32.sh [PORT]
#   PORT defaults to $ESP32_PORT or /dev/ttyUSB0
#   Baud defaults to $ESP32_BAUD or 115200
# Exit Kermit: Ctrl-\ then c, then type "quit"

set -euo pipefail

PORT="${1:-${ESP32_PORT:-/dev/ttyUSB0}}"
BAUD="${ESP32_BAUD:-115200}"

if ! command -v kermit >/dev/null 2>&1; then
  echo "Error: kermit is not installed." >&2
  exit 1
fi

if [[ ! -e "$PORT" ]]; then
  echo "Error: serial port '$PORT' not found." >&2
  echo "Available ports:" >&2
  ls /dev/ttyACM* /dev/ttyUSB* 2>/dev/null >&2 || echo "  (none)" >&2
  exit 1
fi

echo "Connecting to $PORT @ ${BAUD} (8N1). Exit: Ctrl-\\ then c, then 'quit'." >&2
exec kermit -l "$PORT" -b "$BAUD" -8 -C "set carrier-watch off, set flow-control none, connect"
