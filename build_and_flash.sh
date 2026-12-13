#!/usr/bin/env bash
# Build/flash firmware for Guition ESP32-4848S040C using lvgl_micropython.
# Follows FIRMWARE.md (selected options):
#   - BUILD_DIR=~/lvgl_mpy
#   - Keep touch patch / UART REPL fixes
#   - Flash device after build
#
# Requirements:
#   - docker (usable by current user; this script uses sudo docker)
#   - uvx (for esptool/mpremote)
#   - git, python3
#
# Usage:
#   ./build_and_flash.sh [PORT]
# Env:
#   PORT=/dev/ttyUSB0
#   BUILD_DIR=$HOME/lvgl_mpy
#   REPO_URL=https://github.com/lvgl-micropython/lvgl_micropython.git
#   REPO_REF=                 # optional git ref (tag/branch/commit); default: repo default branch
#   IDF_IMAGE=espressif/idf:v5.5.4
#   BOARD=ESP32_GENERIC_S3
#   VARIANT=SPIRAM_OCT
#   SKIP_BUILD=1              # skip clone/build, only flash+copy
#   SKIP_FLASH=1              # skip erase/flash, only copy files
#   SKIP_ERASE=1              # flash without erase (not recommended for major changes)

set -euo pipefail

PORT="${1:-${PORT:-/dev/ttyUSB0}}"
BUILD_DIR="${BUILD_DIR:-$HOME/lvgl_mpy}"
REPO_URL="${REPO_URL:-https://github.com/lvgl-micropython/lvgl_micropython.git}"
REPO_REF="${REPO_REF:-}"
IDF_IMAGE="${IDF_IMAGE:-espressif/idf:v5.5.4}"
BOARD="${BOARD:-ESP32_GENERIC_S3}"
VARIANT="${VARIANT:-SPIRAM_OCT}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }
}

need_cmd docker
need_cmd git
need_cmd python3
need_cmd uvx

echo "== Settings =="
echo "PORT=$PORT"
echo "BUILD_DIR=$BUILD_DIR"
echo "REPO_URL=$REPO_URL"
echo "REPO_REF=${REPO_REF:-<default>}"
echo "IDF_IMAGE=$IDF_IMAGE"
echo "BOARD=$BOARD VARIANT=$VARIANT"
echo

apply_touch_patch() {
  local mp_dir="$1"
  python3 - "$mp_dir" <<'PY'
import sys
from pathlib import Path

mp = Path(sys.argv[1])
candidates = [
    mp / "ports/esp32/machine_pin.c",
    mp / "lib/micropython/ports/esp32/machine_pin.c",
]
p = next((c for c in candidates if c.exists()), None)
if p is None:
    raise SystemExit("ERROR: machine_pin.c not found for touch patch")

s = p.read_text()
if "CONFIG_IDF_TARGET_ESP32S3" in s and "index == 19 || index == 20" in s and "USB_SERIAL_JTAG_USB_PAD_ENABLE" in s:
    print(f"Touch patch already present: {p}")
    raise SystemExit(0)

# v1.29+/lvgl_micropython anchor (includes ESP32C5 block)
old29 = """    #if CONFIG_IDF_TARGET_ESP32C5 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 13 || index == 14) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32C6 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 12 || index == 13) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif

    // configure the pin for gpio"""
new29 = """    #if CONFIG_IDF_TARGET_ESP32C5 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 13 || index == 14) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32C6 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 12 || index == 13) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32S3 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 19 || index == 20) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif

    // configure the pin for gpio"""

# v1.25+ anchor
old = """    #if CONFIG_IDF_TARGET_ESP32C3 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 18 || index == 19) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32C6 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 12 || index == 13) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif

    // configure the pin for gpio"""
new = """    #if CONFIG_IDF_TARGET_ESP32C3 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 18 || index == 19) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32C6 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 12 || index == 13) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32S3 && !MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 19 || index == 20) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif

    // configure the pin for gpio"""

# v1.24.x anchor
old24 = """    #if CONFIG_IDF_TARGET_ESP32C3 && MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 18 || index == 19) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32C6 && CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG_ENABLED
    if (index == 12 || index == 13) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif

    // configure the pin for gpio"""
new24 = """    #if CONFIG_IDF_TARGET_ESP32C3 && MICROPY_HW_ESP_USB_SERIAL_JTAG
    if (index == 18 || index == 19) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32C6 && CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG_ENABLED
    if (index == 12 || index == 13) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif
    #if CONFIG_IDF_TARGET_ESP32S3
    if (index == 19 || index == 20) {
        CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG, USB_SERIAL_JTAG_USB_PAD_ENABLE);
    }
    #endif

    // configure the pin for gpio"""

if old29 in s:
    p.write_text(s.replace(old29, new29))
    print(f"Applied touch patch (v1.29+/lvgl_micropython anchor): {p}")
elif old in s:
    p.write_text(s.replace(old, new))
    print(f"Applied touch patch (v1.25+ anchor): {p}")
elif old24 in s:
    p.write_text(s.replace(old24, new24))
    print(f"Applied touch patch (v1.24 anchor): {p}")
else:
    raise SystemExit(f"ERROR: could not find expected anchor in {p} to apply ESP32-S3 USB-JTAG patch")
PY
}

apply_uart_repl_board_settings() {
  local mp_dir="$1"
  python3 - "$mp_dir" "$BOARD" <<'PY'
import sys
from pathlib import Path
mp = Path(sys.argv[1])
board = sys.argv[2]
candidates = [
    mp / f"ports/esp32/boards/{board}/mpconfigboard.h",
    mp / f"lib/micropython/ports/esp32/boards/{board}/mpconfigboard.h",
]
# Also handle board variants layout in lvgl_micropython (may differ); patch any matching board header.
for p in candidates:
    if not p.exists():
        continue
    s = p.read_text()
    changed = False
    for needle in [
        ("#define MICROPY_HW_ENABLE_UART_REPL", "#define MICROPY_HW_ENABLE_UART_REPL (1)"),
        ("#define MICROPY_HW_ENABLE_USBDEV", "#define MICROPY_HW_ENABLE_USBDEV (0)"),
        ("#define MICROPY_HW_USB_CDC", "#define MICROPY_HW_USB_CDC (0)"),
        ("#define MICROPY_HW_ESP_USB_SERIAL_JTAG", "#define MICROPY_HW_ESP_USB_SERIAL_JTAG (0)"),
    ]:
        key, val = needle
        if key in s:
            import re
            s2 = re.sub(rf"^{re.escape(key)}\s+.*$", val, s, flags=re.M)
            if s2 != s:
                s = s2; changed = True
        else:
            s = s + "\n" + val + "\n"
            changed = True
    if changed:
        p.write_text(s)
        print(f"Patched UART/USB board settings: {p}")
    else:
        print(f"UART/USB board settings already present: {p}")
PY
}

if [[ "${SKIP_BUILD:-0}" != "1" ]]; then
  echo "== Preparing lvgl_micropython source =="
  if [[ -d "$BUILD_DIR/.git" ]]; then
    git -C "$BUILD_DIR" fetch --tags --prune origin
    if [[ -n "$REPO_REF" ]]; then
      git -C "$BUILD_DIR" checkout "$REPO_REF"
    else
      git -C "$BUILD_DIR" pull --ff-only || true
    fi
    git -C "$BUILD_DIR" submodule update --init --recursive
  else
    rm -rf "$BUILD_DIR"
    if [[ -n "$REPO_REF" ]]; then
      git clone --recursive "$REPO_URL" "$BUILD_DIR"
      git -C "$BUILD_DIR" checkout "$REPO_REF"
      git -C "$BUILD_DIR" submodule update --init --recursive
    else
      git clone --recursive "$REPO_URL" "$BUILD_DIR"
    fi
  fi

  echo "== Applying board-specific fixes (touch patch + UART REPL / USB off) =="
  apply_touch_patch "$BUILD_DIR"
  apply_uart_repl_board_settings "$BUILD_DIR" || echo "WARN: could not patch board header automatically (continuing)"
  # Disable BLE to avoid nimble compile mismatch on some lvgl_micropython/IDF combos.
  # Also tune mbedTLS/lwIP to reduce TLS/socket stalls on ESP32-S3.
  for f in "$BUILD_DIR/lib/micropython/ports/esp32/boards/$BOARD/sdkconfig.board" "$BUILD_DIR/ports/esp32/boards/$BOARD/sdkconfig.board"; do
    if [[ -f "$f" ]]; then
      for opt in \
        "CONFIG_BT_ENABLED=n" \
        "CONFIG_BT_NIMBLE_ENABLED=n" \
        "CONFIG_MBEDTLS_SSL_PROTO_TLS1_3=n" \
        "CONFIG_MBEDTLS_SSL_KEEP_PEER_CERTIFICATE=n" \
        "CONFIG_LWIP_SO_RCVTIMEO=y" \
        "CONFIG_LWIP_SO_SNDTIMEO=y" \
        "CONFIG_LWIP_DNS_SUPPORT_MDNS_QUERIES=n" \
        "CONFIG_LWIP_TCPIP_RECVMBOX_SIZE=32" \
        "CONFIG_LWIP_TCP_RECVMBOX_SIZE=16"
      do
        grep -q "$opt" "$f" || echo "$opt" >> "$f"
      done
      echo "Patched sdkconfig.board in $f"
    fi
  done
  # Also disable at MicroPython level (otherwise extmod nimble compiles without IDF BT headers).
  for h in "$BUILD_DIR/lib/micropython/ports/esp32/boards/$BOARD/mpconfigboard.h" "$BUILD_DIR/ports/esp32/boards/$BOARD/mpconfigboard.h"; do
    if [[ -f "$h" ]]; then
      grep -q "MICROPY_PY_BLUETOOTH" "$h" || cat >> "$h" <<'C'

#ifndef MICROPY_PY_BLUETOOTH
#define MICROPY_PY_BLUETOOTH (0)
#endif
#ifndef MICROPY_PY_BLUETOOTH_NIMBLE
#define MICROPY_PY_BLUETOOTH_NIMBLE (0)
#endif
C
      echo "Patched BLE off in $h"
    fi
  done

  echo "== Building firmware with Docker ($IDF_IMAGE) =="
  # Run as root inside container to avoid ESP-IDF tool permission issues; fix ownership after.
  # Build MicroPython port directly (FIRMWARE.md style) to avoid lvgl_micropython make.py IDF bootstrap.
  sudo docker run --rm \
    -v "$BUILD_DIR:/project" \
    -w /project \
    -e HOME=/tmp \
    -e IDF_PATH=/opt/esp/idf \
    "$IDF_IMAGE" \
    bash -lc "set -euo pipefail; \
      git config --global --add safe.directory '*'; \
      . /opt/esp/idf/export.sh >/dev/null; \
      make -C lib/micropython/mpy-cross -j\$(nproc); \
      make -C lib/micropython/ports/esp32 submodules; \
      make -C lib/micropython/ports/esp32 BOARD=$BOARD BOARD_VARIANT=$VARIANT -j\$(nproc)"
  sudo chown -R "$(id -u):$(id -g)" "$BUILD_DIR" 2>/dev/null || true

  echo "== Build artifacts =="
  find "$BUILD_DIR" -maxdepth 6 -type f \( -name 'firmware.bin' -o -name 'micropython.bin' \) | sort | tail -n 20
fi

FIRMWARE_BIN="${FIRMWARE_BIN:-}"
if [[ -z "$FIRMWARE_BIN" ]]; then
  FIRMWARE_BIN="$(find "$BUILD_DIR" -maxdepth 6 -type f -name 'firmware.bin' | sort | tail -n 1 || true)"
fi
if [[ -z "$FIRMWARE_BIN" ]]; then
  FIRMWARE_BIN="$(find "$BUILD_DIR" -maxdepth 6 -type f -name 'micropython.bin' | sort | tail -n 1 || true)"
fi
if [[ -z "$FIRMWARE_BIN" ]]; then
  echo "ERROR: firmware binary not found under $BUILD_DIR" >&2
  exit 1
fi

if [[ "${SKIP_FLASH:-0}" != "1" ]]; then
  echo "== Flashing device ($PORT) =="
  if [[ "${SKIP_ERASE:-0}" != "1" ]]; then
    uvx --from esptool esptool --port "$PORT" erase_flash
  fi
  uvx --from esptool esptool --chip esp32s3 --port "$PORT" --baud 460800 write_flash 0x0 "$FIRMWARE_BIN"
fi

echo "== Copying project files to device =="
uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/esp32_4848s040.py" :esp32_4848s040.py
uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/.wifi_key" :wifi_key
uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/launcher/hw.py" :hw.py
uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/launcher/main.py" :main.py
if [[ -f "$SCRIPT_DIR/.lichess_token" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/.lichess_token" :lichess_token
fi

echo "== Resetting device =="
uvx mpremote connect "$PORT" reset || true

echo "== Done =="
echo "Firmware: $FIRMWARE_BIN"
