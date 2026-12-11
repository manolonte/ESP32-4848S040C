# Agent rules

- Ask the user for confirmation before running any command.

# Project: ESP32-4848S040C (Guition)

## Hardware (confirmed)
- Board: Guition ESP32-4848S040C
- MCU: ESP32-S3 (QFN56) rev v0.2, 16MB flash, 8MB octal PSRAM
- Display: 480x480 ST7701 RGB panel (driver: `esp32_4848s040.py`, from `johnlr/mpy-esp32-4848s040`)
- Touch: GT911 capacitive touch on I2C (SCL=45, SDA=19), addresses 0x5D/0x14
- microSD (TF, SPI mode): CS=42, MOSI=47, SCK=48, MISO=41 (shared with LCD SPI init pins)
- Serial: CH340 on `/dev/ttyUSB0` (115200)

## Current firmware/setup
- MicroPython custom build (ESP32-S3, Octal SPIRAM) flashed at `0x0`.
- Custom build disables USB CDC/JTAG and enables UART REPL so GPIO19/20 are free for GT911 touch.
- Build source dir: `/home/mguerrero/mpy-uart` (board `ESP32_GENERIC_S3_UART`, variant `SPIRAM_OCT`).
- Firmware artifact: `/home/mguerrero/mpy-uart/ports/esp32/build-ESP32_GENERIC_S3_UART-SPIRAM_OCT/firmware.bin`.
- Build toolchain used: Docker image `espressif/idf:v5.5.6` (script uses `sudo docker`).

## Project files
- `main.py`: current on-device demo. Shows static demo screen with counter and WiFi IP/status; opens menu on touch if a valid touch is detected.
- `esp32_4848s040.py`: display driver required by `main.py` (do not replace with GitHub HTML).
- `connect-esp32.sh`: kermit REPL connection script (`/dev/ttyUSB0`, 115200).
- `build_and_flash.sh`: pulls/updates MicroPython master, builds custom firmware, erases/flashes device, copies project files, resets.
- `.wifi_key`: local WiFi credentials (format `SSID:key`, no quotes). **Do not commit or print secrets.** Copied to device as `wifi_key`.
- `AGENTS.md`: this file.

## Deploy/workflow notes
- Only one process can use `/dev/ttyUSB0` at a time (kermit/Thonny/mpremote conflict).
- Copy files: `uvx mpremote connect /dev/ttyUSB0 fs cp <local> :<remote>`
- Reset: `uvx mpremote connect /dev/ttyUSB0 reset` (press RST if port is busy).
- `build_and_flash.sh` supports `SKIP_BUILD=1` and `SKIP_FLASH=1`; it erases flash when flashing.

## Known issues / gotchas
- Stock MicroPython ESP32-S3 build exposed USB-JTAG on GPIO19/20, breaking GT911 touch; custom UART-only build fixed bus access.
- GT911 register addresses are 16-bit: use `addrsize=16` with `readfrom_mem`/`writeto_mem`.
- GT911 may report ghost/stale touch data (`pts=0` / phantom coordinates). `main.py` filters obvious phantom/no-point reads; real touch events were not reliably observed in session.
- BOOT button fallback (GPIO0) was unreliable/inaccessible on this board and is disabled (`BOOT_ENABLED=False`).
- WiFi connect uses `wifi_key` on device (`SSID:key`); shows IP or status on screen.
- WiFi startup can disrupt the RGB display on boot (screen goes black ~2s after WiFi starts). `main.py` connects WiFi after UI is up and reinitializes the display (`DPI()`) after connect as a workaround.
- `mpremote exec/run` can interrupt a running script (Ctrl-C), which can make it look like the app crashed; for boot tests, power-cycle/reset and wait without connecting.
