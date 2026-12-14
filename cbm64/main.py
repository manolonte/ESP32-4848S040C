"""Commodore 64 startup screen"""
# color: #6A5ACD
# Fun CBM64 boot screen for Guition ESP32-4848S040C (480x480 ST7701)
# No functionality - just the classic look. Touch to exit.

import time

try:
    import hw
except Exception:
    hw = None

# globals provided by launcher
try:
    d  # noqa
    fb  # noqa
except NameError:
    from esp32_4848s040 import DPI
    d = DPI()
    fb = d.fbuf

# C64-ish colors (RGB565)
BORDER = hw.rgb(124, 112, 218) if hw else 0x7B9B
BG = hw.rgb(62, 49, 162) if hw else 0x3954
TEXT = hw.rgb(124, 112, 218) if hw else 0x7B9B


def draw_screen():
    fb.fill(BORDER)
    # inner screen area (C64-like proportions), centered
    x0, y0, w, h = 40, 60, 400, 320
    fb.fill_rect(x0, y0, w, h, BG)

    # Use 8x8 font, scale 1. 40 columns * 8 = 320px fits inside 400px.
    tx = x0 + 40
    ty = y0 + 24
    line_h = 16

    lines = [
        "",
        "    **** COMMODORE 64 BASIC V2 ****",
        "",
        " 64K RAM SYSTEM  38911 BASIC BYTES FREE",
        "",
        "READY.",
    ]
    for i, line in enumerate(lines):
        if line:
            fb.text(line, tx, ty + i * line_h, TEXT)
    d.show()
    return tx, ty + len(lines) * line_h


def main():
    if hw:
        try:
            hw.touch_init()
        except Exception:
            pass

    cursor_x, cursor_y = draw_screen()
    cursor_on = True
    last = time.ticks_ms()

    while True:
        # blinking cursor
        now = time.ticks_ms()
        if time.ticks_diff(now, last) >= 500:
            cursor_on = not cursor_on
            last = now
            if cursor_on:
                fb.fill_rect(cursor_x, cursor_y, 8, 8, TEXT)
            else:
                fb.fill_rect(cursor_x, cursor_y, 8, 8, BG)
            d.show()

        # touch to exit
        if hw:
            p = hw.touch_read()
            if p is not None:
                # wait for release
                while hw.touch_read() is not None:
                    time.sleep_ms(20)
                try:
                    fb.fill(0x0000)
                    d.show()
                except Exception:
                    pass
                return
        time.sleep_ms(40)


try:
    main()
except Exception as e:
    try:
        fb.fill(0x0000)
        fb.text("CBM64 error:", 10, 10, 0xF800)
        fb.text(str(e)[:52], 10, 30, 0xFFFF)
        d.show()
        if hw:
            hw.touch_wait(timeout_ms=10000)
    except Exception:
        pass
