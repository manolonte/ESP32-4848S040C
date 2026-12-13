## Firmware building instructions

- Use lvgl_micropython project: https://github.com/lvgl-micropython/lvgl_micropython
- Preferably use MicroPython and IDF versions from lvgl_micropython project (MicroPython v1.29.0 (Estable): Usa ESP-IDF v5.5.4) or other if the project is updated
- Si compilas manualmente con ESP-IDF para la placa ESP32-4848S040C, recuerda exportar siempre el entorno (source export.sh) y pasar los argumentos de memoria Octal para que el compilador configure bien los 8 MB de PSRAM:
  - Use arguments: `make BOARD=ESP32_GENERIC_S3 BOARD_VARIANT=SPIRAM_OCT`

## Build/flash plan (ESP32-4848S040C) (selected)

Selected options:
- Build source dir: `~/lvgl_mpy`
- Keep touch patch / UART REPL fixes: **yes**
- Flash device after build: **yes** (`/dev/ttyUSB0`)

1. **Prepare source**
   - Clone/update `lvgl_micropython` in `~/lvgl_mpy`.
   - Use the versions recommended by the project (currently MicroPython v1.29.0 stable + ESP-IDF v5.5.4, unless project docs change).

2. **Apply board-specific fixes (required for this board)**
   - Enable **UART REPL** (CH340 `/dev/ttyUSB0`) and disable USB CDC/JTAG REPL so GPIO19/20 are not claimed by USB-JTAG.
   - Reapply the ESP32-S3 USB-JTAG pad-disable patch for **GPIO19/20** (GT911 touch uses `SCL=45`, `SDA=19`).
   - Keep Octal SPIRAM config for 8MB PSRAM (`SPIRAM_OCT`).

3. **Build**
   - Export ESP-IDF environment (`source export.sh` from the selected ESP-IDF install), or use Docker image `espressif/idf:v5.5.4`.
   - Build with:
     - `make BOARD=ESP32_GENERIC_S3 BOARD_VARIANT=SPIRAM_OCT`

4. **Flash**
   - Flash firmware to `/dev/ttyUSB0` (esptool).
   - Reset board after flash.

5. **Deploy project files**
   - Copy required runtime files to device:
     - `esp32_4848s040.py`
     - `launcher/hw.py` -> `hw.py`
     - `launcher/main.py` -> `main.py`
     - `.wifi_key` -> `wifi_key` (local secret, do not commit)
     - `.lichess_token` -> `lichess_token` (local secret, do not commit)
   - SD apps (e.g. `chess.py`) remain on SD card unless explicitly updated.

6. **Verify**
   - Boot launcher, confirm WiFi connects and display initializes.
   - Confirm GT911 touch works.
   - Confirm Lichess TLS/account fetch works (no proxy) before testing chess flow.

## Current status (2026-12-12)

- `build_and_flash.sh` was rewritten for the `lvgl_micropython` flow (`~/lvgl_mpy`, Docker `espressif/idf:v5.5.4`, `BOARD=ESP32_GENERIC_S3`, `BOARD_VARIANT=SPIRAM_OCT`), builds MicroPython port directly (`make -C lib/micropython/mpy-cross` + `make -C lib/micropython/ports/esp32 ...`) to avoid `make.py` ESP-IDF bootstrap.
- Touch patch (ESP32-S3 USB-JTAG GPIO19/20 pad disable) and UART/USB board settings are applied by the script; touch patch matcher updated for v1.29.x-style `machine_pin.c`.
- `lvgl_micropython` master build hit NimBLE compile mismatch (`extmod/nimble/modbluetooth_nimble.c` vs ESP-IDF headers, `ble_hs_max_attrs`). Workaround added in script: force `CONFIG_BT_ENABLED=n` and `CONFIG_BT_NIMBLE_ENABLED=n` in `ESP32_GENERIC_S3/sdkconfig.board`.
- A previous Docker build (run as root) left root-owned `build-ESP32_GENERIC_S3-SPIRAM_OCT` artifacts; cleanup may require `sudo rm -rf` before rebuild.
- Previous flashed firmware (MicroPython v1.26.0 + ESP-IDF 5.4.1, custom UART/PSRAM build) showed intermittent direct Lichess TLS handshake blocking at `ssl.wrap_socket()` (Python timeout not honored), causing chess app to hang after "Connecting...". Goal of lvgl_micropython rebuild is to keep touch/UART fixes and get reliable direct TLS to Lichess.

