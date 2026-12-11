#!/usr/bin/env bash
# Build custom MicroPython (ESP32-S3, UART REPL, no USB-JTAG/CDC, Octal SPIRAM)
# for Guition ESP32-4848S040C, then flash it and copy project files.
#
# Requirements:
#   - docker (usable by current user; this script uses sudo docker)
#   - uvx (for esptool/mpremote) or esptool.py/mpremote installed
#   - USB device connected (default: /dev/ttyUSB0)
#
# Usage:
#   ./build_and_flash.sh [PORT]
# Env:
#   PORT=/dev/ttyUSB0           serial port
#   BUILD_DIR=$HOME/mpy-uart    MicroPython source/build directory
#   MICROPY_VERSION=v1.26.0     MicroPython git tag/branch/commit (default: stable release)
#   IDF_IMAGE=espressif/idf:v5.3.2
#   SKIP_BUILD=1                skip clone/build, only flash+copy
#   SKIP_FLASH=1                skip erase/flash, only copy files
#   SKIP_ERASE=1                flash without erase (faster reflash; use with care)

set -euo pipefail

PORT="${1:-${PORT:-/dev/ttyUSB0}}"
BUILD_DIR="${BUILD_DIR:-$HOME/mpy-uart}"
MICROPY_VERSION="${MICROPY_VERSION:-v1.26.0}"
IDF_IMAGE="${IDF_IMAGE:-espressif/idf:v5.4.1}"
BOARD="ESP32_GENERIC_S3_UART"
VARIANT="SPIRAM_OCT"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }
}

need_cmd docker
need_cmd git
need_cmd uvx

echo "== Settings =="
echo "PORT=$PORT"
echo "BUILD_DIR=$BUILD_DIR"
echo "MICROPY_VERSION=$MICROPY_VERSION"
echo "IDF_IMAGE=$IDF_IMAGE"
echo "BOARD=$BOARD VARIANT=$VARIANT"
echo

if [[ "${SKIP_BUILD:-0}" != "1" ]]; then
  echo "== Fetching MicroPython source ($MICROPY_VERSION) =="
  if [[ -d "$BUILD_DIR/.git" ]]; then
    # Remove generated files / local patched files that may conflict with git checkout.
    rm -f "$BUILD_DIR/ports/esp32/partitions-16MiB.csv"
    git -C "$BUILD_DIR" checkout -- ports/esp32/machine_pin.c 2>/dev/null || true
    git -C "$BUILD_DIR" fetch --depth 1 origin "$MICROPY_VERSION" || git -C "$BUILD_DIR" fetch --depth 1 origin tag "$MICROPY_VERSION"
    git -C "$BUILD_DIR" checkout --detach FETCH_HEAD
    git -C "$BUILD_DIR" submodule update --init --depth 1 lib/micropython-lib lib/berkeley-db-1.xx
  else
    rm -rf "$BUILD_DIR"
    git clone --depth 1 --branch "$MICROPY_VERSION" https://github.com/micropython/micropython.git "$BUILD_DIR"
    git -C "$BUILD_DIR" submodule update --init --depth 1 lib/micropython-lib lib/berkeley-db-1.xx
  fi

  echo "== Applying local patches =="
  python3 - "$BUILD_DIR" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]) / "ports/esp32/machine_pin.c"
s = p.read_text()

if "CONFIG_IDF_TARGET_ESP32S3" in s and "index == 19 || index == 20" in s and "USB_SERIAL_JTAG_USB_PAD_ENABLE" in s:
    print("machine_pin.c ESP32-S3 USB-JTAG patch already present")
    raise SystemExit(0)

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

if old in s:
    p.write_text(s.replace(old, new))
    print("Applied ESP32-S3 USB-JTAG GPIO19/20 patch to machine_pin.c (v1.25+ anchor)")
elif old24 in s:
    p.write_text(s.replace(old24, new24))
    print("Applied ESP32-S3 USB-JTAG GPIO19/20 patch to machine_pin.c (v1.24 anchor)")
else:
    raise SystemExit("ERROR: could not find expected anchor in machine_pin.c to apply ESP32-S3 USB-JTAG patch")
PY

  echo "== Creating custom board config (UART REPL, no USB, Octal SPIRAM) =="
  mkdir -p "$BUILD_DIR/ports/esp32/boards/$BOARD"
  cat > "$BUILD_DIR/ports/esp32/boards/$BOARD/board.json" <<'JSON'
{
    "deploy": ["../deploy_s3.md"],
    "docs": "",
    "features": ["BLE", "External Flash", "External RAM", "WiFi"],
    "images": ["generic_s3.jpg"],
    "mcu": "esp32s3",
    "product": "Generic ESP32-S3 (UART, Octal-SPIRAM)",
    "thumbnail": "",
    "url": "https://www.espressif.com/en/products/modules",
    "vendor": "Espressif"
}
JSON
  cat > "$BUILD_DIR/ports/esp32/boards/$BOARD/mpconfigboard.cmake" <<'CMAKE'
set(IDF_TARGET esp32s3)

set(SDKCONFIG_DEFAULTS
    boards/sdkconfig.base
    boards/sdkconfig.ble
    boards/sdkconfig.spiram_sx
    ${MICROPY_BOARD_DIR}/sdkconfig.board
)
CMAKE
  cat > "$BUILD_DIR/ports/esp32/boards/$BOARD/mpconfigboard.h" <<'H'
#ifndef MICROPY_HW_BOARD_NAME
#define MICROPY_HW_BOARD_NAME               "Generic ESP32S3 module (UART)"
#endif
#define MICROPY_HW_MCU_NAME                 "ESP32S3"

// Keep UART REPL for CH340-connected board and disable USB CDC/JTAG (frees GPIO19/20).
#define MICROPY_HW_ENABLE_UART_REPL         (1)
#define MICROPY_HW_ENABLE_USBDEV            (0)
#define MICROPY_HW_USB_CDC                  (0)
#define MICROPY_HW_ESP_USB_SERIAL_JTAG      (0)
// Avoid legacy/new I2C driver conflict on ESP32-S3 (IDF 5.4+).
#define MICROPY_PY_MACHINE_I2C_TARGET       (0)
H
  cat > "$BUILD_DIR/ports/esp32/boards/$BOARD/mpconfigvariant_${VARIANT}.cmake" <<'CMAKE'
set(SDKCONFIG_DEFAULTS
    ${SDKCONFIG_DEFAULTS}
    boards/sdkconfig.240mhz
    boards/sdkconfig.spiram_oct
)

list(APPEND MICROPY_DEF_BOARD
    MICROPY_HW_BOARD_NAME="Generic ESP32S3 module (UART, Octal-SPIRAM)"
)
CMAKE

  cat > "$BUILD_DIR/ports/esp32/boards/$BOARD/sdkconfig.board" <<'SDK'
CONFIG_ESPTOOLPY_FLASHMODE_QIO=y
CONFIG_ESPTOOLPY_FLASHFREQ_80M=y

# Override base 4MB setting - explicitly disable smaller sizes
# CONFIG_ESPTOOLPY_FLASHSIZE_1MB is not set
# CONFIG_ESPTOOLPY_FLASHSIZE_2MB is not set
# CONFIG_ESPTOOLPY_FLASHSIZE_4MB is not set
# CONFIG_ESPTOOLPY_FLASHSIZE_8MB is not set
CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y
# CONFIG_ESPTOOLPY_FLASHSIZE_32MB is not set
CONFIG_ESPTOOLPY_FLASHSIZE="16MB"

CONFIG_PARTITION_TABLE_CUSTOM=y
CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions-16MiB.csv"

# Disable USB / USB-serial-jtag so GPIO19/20 are free for GT911 touch.
# (UART REPL is used via CH340.)
CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=n
# CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG is not set
CONFIG_ESP_CONSOLE_SECONDARY_NONE=y
CONFIG_ESP_CONSOLE_UART_DEFAULT=y
CONFIG_ESP_CONSOLE_UART=y
CONFIG_ESP_CONSOLE_UART_NUM=0

# mbedTLS: dynamic buffers can help avoid TLS handshake stalls on memory-constrained TLS peers.
CONFIG_MBEDTLS_DYNAMIC_BUFFER=y
CONFIG_MBEDTLS_DYNAMIC_FREE_PEER_CERT=y
CONFIG_MBEDTLS_DYNAMIC_FREE_CONFIG_DATA=y
CONFIG_MBEDTLS_DYNAMIC_FREE_CA_CERT=y
# Try TLS 1.2 only (TLS 1.3 handshake has caused hangs on some ESP32-S3 builds).
CONFIG_MBEDTLS_SSL_PROTO_TLS1_3=n
SDK

  cat > "$BUILD_DIR/ports/esp32/partitions-16MiB.csv" <<'CSV'
# This partition table is for 16MiB flash devices with OTA support.
# Name,   Type, SubType, Offset,   Size,     Flags
nvs,      data, nvs,     0x9000,   0x4000,
otadata,  data, ota,     0xd000,   0x2000,
phy_init, data, phy,     0xf000,   0x1000,
ota_0,    app,  ota_0,   0x10000,  0x270000,
ota_1,    app,  ota_1,   0x280000, 0x270000,
vfs,      data, fat,     0x4f0000, 0xB10000,
CSV

  echo "== Building firmware with Docker ($IDF_IMAGE) =="
  sudo docker run --rm -v "$BUILD_DIR:/project" -w /project "$IDF_IMAGE" bash -lc "
    set -e
    git config --global --add safe.directory '*'
    . /opt/esp/idf/export.sh
    python3 -m pip install -U pyelftools
    rm -rf ports/esp32/build-${BOARD}-${VARIANT}
    rm -rf ports/esp32/managed_components ports/esp32/dependencies.lock
    make -C mpy-cross -j\$(nproc)
    make -C ports/esp32 submodules BOARD=${BOARD} BOARD_VARIANT=${VARIANT}
    make -C ports/esp32 -j\$(nproc) BOARD=${BOARD} BOARD_VARIANT=${VARIANT}
    ls -lh ports/esp32/build-${BOARD}-${VARIANT}/firmware.bin ports/esp32/build-${BOARD}-${VARIANT}/micropython.bin
  "
else
  echo "== SKIP_BUILD=1: using existing build =="
fi

FIRMWARE="$BUILD_DIR/ports/esp32/build-${BOARD}-${VARIANT}/firmware.bin"
if [[ ! -f "$FIRMWARE" ]]; then
  echo "Firmware not found: $FIRMWARE" >&2
  exit 1
fi

if [[ "${SKIP_FLASH:-0}" != "1" ]]; then
  if [[ "${SKIP_ERASE:-0}" != "1" ]]; then
    echo "== Erasing and flashing device ($PORT) =="
    uvx --from esptool esptool --port "$PORT" erase_flash
  else
    echo "== SKIP_ERASE=1: flashing without erase ($PORT) =="
  fi
  uvx --from esptool esptool --port "$PORT" --baud 460800 write_flash 0 "$FIRMWARE"
  sleep 2
else
  echo "== SKIP_FLASH=1: skipping erase/flash =="
fi

echo "== Copying project files to device =="
# Copy driver first (required by main.py), then optional files if present.
if [[ -f "$SCRIPT_DIR/esp32_4848s040.py" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/esp32_4848s040.py" :esp32_4848s040.py
fi
if [[ -f "$SCRIPT_DIR/.wifi_key" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/.wifi_key" :wifi_key
fi
if [[ -f "$SCRIPT_DIR/boot.py" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/boot.py" :boot.py
fi
# Prefer launcher app + hw module when present; fallback to root main.py.
if [[ -f "$SCRIPT_DIR/launcher/hw.py" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/launcher/hw.py" :hw.py
fi
if [[ -f "$SCRIPT_DIR/launcher/main.py" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/launcher/main.py" :main.py
elif [[ -f "$SCRIPT_DIR/main.py" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/main.py" :main.py
fi
if [[ -f "$SCRIPT_DIR/.lichess_token" ]]; then
  uvx mpremote connect "$PORT" fs cp "$SCRIPT_DIR/.lichess_token" :lichess_token
fi

echo "== Resetting device =="
uvx mpremote connect "$PORT" reset || true

echo "== Done =="
echo "Firmware: $FIRMWARE"
