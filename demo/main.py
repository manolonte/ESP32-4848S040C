# main.py - text + touch menu demo for Guition ESP32-4848S040 (480x480 ST7701)
# Copy this file to the device as main.py (runs on boot).
#
# Requires esp32_4848s040.py on the device:
#   https://github.com/johnlr/mpy-esp32-4848s040
#
# Copy files with mpremote (close kermit first):
#   uvx mpremote connect /dev/ttyUSB0 fs cp esp32_4848s040.py :esp32_4848s040.py
#   uvx mpremote connect /dev/ttyUSB0 fs cp main.py :main.py
#   uvx mpremote connect /dev/ttyUSB0 reset

import os
import sys
import time

import network
from machine import Pin, SDCard, SoftI2C

from esp32_4848s040 import DPI

# BOOT button fallback (GPIO0) for boards where GT911 touch is not responding.
# Disabled by default: GPIO0 is not reliably accessible/usable on this board.
BOOT_ENABLED = False
boot_btn = Pin(0, Pin.IN, Pin.PULL_UP)


# --- SD card -----------------------------------------------------------------

sdcard = None


def mount_sd():
    """Mount microSD card at /sd (SPI mode). Returns status string."""
    global sdcard
    try:
        sdcard = SDCard(slot=2, sck=Pin(48), mosi=Pin(47), miso=Pin(41), cs=Pin(42))
        try:
            os.mkdir("/sd")
        except Exception:
            pass
        try:
            os.umount("/sd")
        except Exception:
            pass
        os.mount(sdcard, "/sd")
        return "SD: mounted (/sd)"
    except Exception as e:
        sdcard = None
        return "SD: not mounted"


# --- WiFi --------------------------------------------------------------------

def load_wifi_key(path="wifi_key"):
    """Load 'SSID:key' from a local file (not shown on screen/logs)."""
    try:
        with open(path) as f:
            line = f.read().strip()
        if ":" in line:
            ssid, pwd = line.split(":", 1)
            ssid = ssid.strip()
            if ssid:
                return ssid, pwd
    except Exception:
        pass
    return None, None


def wifi_connect(timeout_ms=10000, attempts=3):
    ssid, pwd = load_wifi_key()
    if not ssid:
        return "no wifi_key"

    wlan = network.WLAN(network.STA_IF)
    last_err = "wifi: not connected"
    for _ in range(attempts):
        try:
            try:
                if wlan.isconnected():
                    return wlan.ifconfig()[0]
            except Exception:
                pass

            try:
                wlan.active(False)
                time.sleep_ms(300)
            except Exception:
                pass
            wlan.active(True)
            time.sleep_ms(300)

            try:
                wlan.connect(ssid, pwd)
            except OSError:
                # Recover from ESP32 "Wifi Internal State Error"
                try:
                    wlan.active(False)
                    time.sleep_ms(500)
                    wlan.active(True)
                    time.sleep_ms(300)
                    wlan.connect(ssid, pwd)
                except Exception as e:
                    last_err = "wifi: error"
                    time.sleep_ms(500)
                    continue

            t0 = time.ticks_ms()
            while not wlan.isconnected() and time.ticks_diff(time.ticks_ms(), t0) < timeout_ms:
                time.sleep_ms(250)

            if wlan.isconnected():
                return wlan.ifconfig()[0]
            last_err = "wifi: not connected"
        except Exception:
            last_err = "wifi: error"
        time.sleep_ms(500)

    try:
        wlan.active(False)
    except Exception:
        pass
    return last_err


# --- colors (RGB565) ---------------------------------------------------------

def rgb(r, g, b):
    """Convert 8-bit RGB to RGB565."""
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


BLACK = rgb(0, 0, 0)
WHITE = rgb(255, 255, 255)
GREEN = rgb(0, 220, 120)
CYAN = rgb(0, 200, 255)
YELLOW = rgb(255, 220, 0)
GRAY = rgb(90, 90, 90)
DARK = rgb(30, 30, 40)
BLUE = rgb(40, 90, 200)
RED = rgb(220, 60, 60)
ORANGE = rgb(255, 140, 0)
PURPLE = rgb(160, 80, 220)


# --- touch (GT911, I2C) ------------------------------------------------------
# Guition ESP32-4848S040: SDA=GPIO19, SCL=GPIO45.
# Use SoftI2C (hardware I2C can hang on this board/firmware combo).

TOUCH_ADDR = None
i2c = None


def touch_init():
    global i2c, TOUCH_ADDR
    try:
        i2c = SoftI2C(scl=Pin(45), sda=Pin(19), freq=100000)
        devices = i2c.scan()
        # Prefer 0x5D, but validate GT911 product ID (16-bit register address).
        for addr in (0x5D, 0x14):
            if addr in devices:
                try:
                    prod = i2c.readfrom_mem(addr, 0x8140, 4, addrsize=16)
                    if prod[:3] == b"911":
                        TOUCH_ADDR = addr
                        return TOUCH_ADDR
                except Exception:
                    pass
        TOUCH_ADDR = 0x5D if 0x5D in devices else (0x14 if 0x14 in devices else None)
        return TOUCH_ADDR
    except Exception:
        TOUCH_ADDR = None
        return None


def touch_read():
    """Return (x, y) when a touch is active, else None."""
    if i2c is None or TOUCH_ADDR is None:
        return None
    try:
        status = i2c.readfrom_mem(TOUCH_ADDR, 0x814E, 1, addrsize=16)[0]
        if status & 0x80:
            points = status & 0x0F
            if 1 <= points <= 5:
                # First point: track_id, x_lo, x_hi, y_lo, y_hi, size_lo, size_hi, reserved
                p = i2c.readfrom_mem(TOUCH_ADDR, 0x814F, 8, addrsize=16)
                # Clear status so next touch is reported cleanly.
                i2c.writeto_mem(TOUCH_ADDR, 0x814E, b"\x00", addrsize=16)
                track_id = p[0]
                x = p[1] | (p[2] << 8)
                y = p[3] | (p[4] << 8)
                # Ignore phantom/noise reads (e.g. bogus x=0,y=0, invalid track id).
                if track_id <= 5 and (x != 0 or y != 0) and 0 <= x < 480 and 0 <= y < 480:
                    return (x, y)
            else:
                i2c.writeto_mem(TOUCH_ADDR, 0x814E, b"\x00", addrsize=16)
    except Exception:
        pass
    return None


def wait_for_tap(timeout_ms=None, poll_ms=30):
    """Wait for a touch press+release and return (x, y) of the press."""
    start = time.ticks_ms()
    pressed = None
    while True:
        p = touch_read()
        if p is not None:
            pressed = p
            # Wait for release (debounce).
            while touch_read() is not None:
                time.sleep_ms(20)
            time.sleep_ms(80)
            return pressed
        if timeout_ms is not None and time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
            return None
        time.sleep_ms(poll_ms)


def button_event(timeout_ms=None, poll_ms=20):
    """Return 'short', 'long', or None for BOOT button (GPIO0)."""
    start = time.ticks_ms()
    while True:
        if boot_btn.value() == 0:
            t0 = time.ticks_ms()
            while boot_btn.value() == 0:
                time.sleep_ms(20)
                if time.ticks_diff(time.ticks_ms(), t0) > 700:
                    # Wait for release then report long press.
                    while boot_btn.value() == 0:
                        time.sleep_ms(20)
                    time.sleep_ms(60)
                    return "long"
            time.sleep_ms(60)
            return "short"
        if timeout_ms is not None and time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
            return None
        time.sleep_ms(poll_ms)


# --- UI helpers --------------------------------------------------------------

def center_text(fb, text, y, color, scale=1):
    # framebuf built-in font is 8x8 pixels.
    x = max(0, (480 - len(text) * 8 * scale) // 2)
    if scale == 1:
        fb.text(text, x, y, color)
    else:
        # Simple scaled text by drawing into a temporary buffer is not available;
        # draw character-by-character using pixel expansion.
        cx = x
        for ch in text:
            draw_char_scaled(fb, ch, cx, y, color, scale)
            cx += 8 * scale


def draw_char_scaled(fb, ch, x, y, color, scale):
    # Render one 8x8 glyph by drawing it into a tiny FrameBuffer then expanding.
    import framebuf

    buf = bytearray(8 * 8 * 2)
    tmp = framebuf.FrameBuffer(buf, 8, 8, framebuf.RGB565)
    tmp.fill(0)
    tmp.text(ch, 0, 0, color)
    for yy in range(8):
        for xx in range(8):
            if tmp.pixel(xx, yy) != 0:
                fb.fill_rect(x + xx * scale, y + yy * scale, scale, scale, color)


def draw_button(fb, x, y, w, h, label, fill, border=WHITE, text_color=WHITE):
    fb.fill_rect(x, y, w, h, fill)
    fb.rect(x, y, w, h, border)
    fb.rect(x + 1, y + 1, w - 2, h - 2, border)
    tx = x + max(0, (w - len(label) * 8) // 2)
    ty = y + max(0, (h - 8) // 2)
    fb.text(label, tx, ty, text_color)


# --- screens -----------------------------------------------------------------

def draw_demo_screen(d, fb, counter, touch_ok, ip_text="", sd_text=""):
    fb.fill(BLACK)
    fb.rect(10, 10, 460, 460, CYAN)
    fb.rect(12, 12, 456, 456, CYAN)

    fb.text("ESP32-4848S040", 160, 40, WHITE)
    fb.text("MicroPython demo", 156, 56, GREEN)

    lines = [
        ("Board:   Guition ESP32-S3 4848S040", YELLOW),
        ("Display: 480x480 ST7701 RGB", WHITE),
        ("MCU:     ESP32-S3 / 8MB PSRAM", WHITE),
        ("Python:  MicroPython 1.29.0", WHITE),
        ("IP:      " + (ip_text or "..."), CYAN),
        ("SD:      " + (sd_text or "..."), ORANGE),
        ("", WHITE),
        ("Hello from OpenCode!", CYAN),
    ]

    y = 120
    for text, color in lines:
        if text:
            fb.text(text, 40, y, color)
        y += 24

    fb.text("Counter:", 40, 320, GRAY)
    fb.fill_rect(120, 312, 120, 24, BLACK)
    fb.text(str(counter), 120, 320, GREEN)

    if touch_ok:
        fb.text("Touch screen for menu", 140, 390, ORANGE)
    else:
        fb.text("Touch not detected (GT911)", 100, 390, RED)
        fb.text("Showing static demo screen", 112, 410, GRAY)
    fb.text("Ctrl+C in REPL to stop", 124, 440, GRAY)
    d.show()


MENU_ITEMS = [
    ("Blue theme", BLUE),
    ("Green theme", rgb(20, 120, 60)),
    ("Purple theme", PURPLE),
    ("About / Info", rgb(70, 70, 80)),
]


def draw_menu_screen(d, fb, selected=None):
    fb.fill(rgb(15, 18, 28))
    center_text(fb, "MENU", 28, WHITE)
    fb.text("Auto demo mode (touch works if detected)", 72, 56, GRAY)
    fb.hline(40, 84, 400, CYAN)

    btn_x = 60
    btn_w = 360
    btn_h = 56
    start_y = 120
    gap = 18

    for i, (label, fill) in enumerate(MENU_ITEMS):
        y = start_y + i * (btn_h + gap)
        border = YELLOW if selected == i else WHITE
        text_color = BLACK if selected == i else WHITE
        draw_button(fb, btn_x, y, btn_w, btn_h, label, fill, border, text_color)

    back_selected = selected == len(MENU_ITEMS)
    draw_button(
        fb,
        140,
        420,
        200,
        40,
        "Back to demo",
        rgb(80, 80, 90) if back_selected else rgb(50, 50, 55),
        YELLOW if back_selected else GRAY,
        BLACK if back_selected else WHITE,
    )
    d.show()


def menu_hit(x, y):
    """Return menu index, 'back', or None."""
    btn_x = 60
    btn_w = 360
    btn_h = 56
    start_y = 120
    gap = 18

    for i in range(len(MENU_ITEMS)):
        by = start_y + i * (btn_h + gap)
        if btn_x <= x <= btn_x + btn_w and by <= y <= by + btn_h:
            return i

    if 140 <= x <= 340 and 420 <= y <= 460:
        return "back"
    return None


def show_option_screen(d, fb, index, auto=False):
    label, color = MENU_ITEMS[index]
    fb.fill(BLACK)

    if index == 0:
        fb.fill(rgb(10, 25, 70))
        center_text(fb, "BLUE THEME", 60, WHITE)
        fb.text("You selected: " + label, 120, 120, CYAN)
        fb.text("Touch/BOOT input works!", 132, 160, WHITE)
    elif index == 1:
        fb.fill(rgb(10, 50, 25))
        center_text(fb, "GREEN THEME", 60, WHITE)
        fb.text("You selected: " + label, 120, 120, GREEN)
        fb.text("MicroPython + ESP32-S3 = OK", 104, 160, WHITE)
    elif index == 2:
        fb.fill(rgb(45, 15, 60))
        center_text(fb, "PURPLE THEME", 60, WHITE)
        fb.text("You selected: " + label, 116, 120, rgb(220, 160, 255))
        fb.text("Nice choice.", 188, 160, WHITE)
    elif index == 3:
        fb.fill(rgb(20, 20, 24))
        center_text(fb, "ABOUT / INFO", 60, YELLOW)
        info = [
            "Board: ESP32-4848S040C",
            "MCU:   ESP32-S3 (16MB flash, 8MB PSRAM)",
            "LCD:   480x480 ST7701 RGB",
            "Touch: GT911 (I2C)",
            "FW:    MicroPython 1.29.0 (Octal-SPIRAM)",
            "Driver: johnlr/mpy-esp32-4848s040",
        ]
        y = 120
        for line in info:
            fb.text(line, 40, y, WHITE)
            y += 28

    fb.text("Touch to return / auto return in 2s", 92, 420, YELLOW)
    d.show()
    # Wait for touch or BOOT button (or auto timeout).
    start = time.ticks_ms()
    while True:
        if wait_for_tap(timeout_ms=50) is not None:
            return
        if BOOT_ENABLED and boot_btn.value() == 0:
            while boot_btn.value() == 0:
                time.sleep_ms(20)
            time.sleep_ms(60)
            return
        if auto and time.ticks_diff(time.ticks_ms(), start) > 2200:
            return


def run_menu(d, fb, auto=False):
    selected = 0
    draw_menu_screen(d, fb, selected=selected)
    last_auto = time.ticks_ms()
    while True:
        # Touch input
        p = touch_read()
        if p is not None:
            # Wait for release (debounce).
            while touch_read() is not None:
                time.sleep_ms(20)
            time.sleep_ms(80)
            x, y = p
            hit = menu_hit(x, y)
            if hit == "back":
                return
            if isinstance(hit, int):
                selected = hit
                draw_menu_screen(d, fb, selected=selected)
                time.sleep_ms(150)
                show_option_screen(d, fb, selected, auto=auto)
                draw_menu_screen(d, fb, selected=selected)
                last_auto = time.ticks_ms()
            continue

        # BOOT button input: short = next, long = select
        if BOOT_ENABLED and boot_btn.value() == 0:
            t0 = time.ticks_ms()
            while boot_btn.value() == 0:
                time.sleep_ms(20)
                if time.ticks_diff(time.ticks_ms(), t0) > 700:
                    while boot_btn.value() == 0:
                        time.sleep_ms(20)
                    time.sleep_ms(60)
                    # Long press: select current item / back.
                    if selected == len(MENU_ITEMS):
                        return
                    draw_menu_screen(d, fb, selected=selected)
                    time.sleep_ms(100)
                    show_option_screen(d, fb, selected, auto=auto)
                    draw_menu_screen(d, fb, selected=selected)
                    last_auto = time.ticks_ms()
                    break
            else:
                time.sleep_ms(60)
                # Short press: move to next item (including Back)
                selected = (selected + 1) % (len(MENU_ITEMS) + 1)
                draw_menu_screen(d, fb, selected=selected)
                last_auto = time.ticks_ms()
            continue

        # Auto demo mode: move/select options automatically.
        if auto and time.ticks_diff(time.ticks_ms(), last_auto) > 1800:
            if selected == len(MENU_ITEMS):
                return
            draw_menu_screen(d, fb, selected=selected)
            time.sleep_ms(250)
            show_option_screen(d, fb, selected, auto=True)
            selected = (selected + 1) % (len(MENU_ITEMS) + 1)
            draw_menu_screen(d, fb, selected=selected)
            last_auto = time.ticks_ms()
            continue

        time.sleep_ms(30)


# --- main --------------------------------------------------------------------

def main():
    # Initialize the display (takes ~1.7s: panel init + DMA setup).
    d = DPI()
    fb = d.fbuf  # framebuf.FrameBuffer (480x480, RGB565)

    touch_ok = touch_init() is not None

    # Static demo screen with live counter (no auto menu).
    n = 0
    last = time.ticks_ms()
    ip_text = "wifi: pending"
    wifi_started = False
    wifi_t0 = time.ticks_ms()
    sd_text = mount_sd()
    draw_demo_screen(d, fb, n, touch_ok, ip_text, sd_text)

    while True:
        p = touch_read()
        if p is not None and touch_ok:
            # Touch detected: open menu (manual).
            while touch_read() is not None:
                time.sleep_ms(20)
            time.sleep_ms(80)
            run_menu(d, fb, auto=False)
            draw_demo_screen(d, fb, n, touch_ok, ip_text, sd_text)
            last = time.ticks_ms()
            continue

        # Connect WiFi once after UI is up (avoids boot-time black screen).
        if not wifi_started and time.ticks_diff(time.ticks_ms(), wifi_t0) > 2000:
            wifi_started = True
            ip_text = "connecting..."
            draw_demo_screen(d, fb, n, touch_ok, ip_text, sd_text)
            ip_text = wifi_connect()
            # WiFi can disrupt RGB DMA on this board; reinit display after connect.
            try:
                d2 = DPI()
                d = d2
                fb = d.fbuf
            except Exception:
                pass
            draw_demo_screen(d, fb, n, touch_ok, ip_text, sd_text)
            last = time.ticks_ms()

        if time.ticks_diff(time.ticks_ms(), last) >= 1000:
            n += 1
            last = time.ticks_ms()
            fb.fill_rect(120, 312, 120, 24, BLACK)
            fb.text(str(n), 120, 320, GREEN)
            d.show()

        time.sleep_ms(30)


try:
    main()
except KeyboardInterrupt:
    # Leave a small message if interrupted from REPL.
    pass
except Exception as e:
    try:
        with open("error.log", "w") as f:
            sys.print_exception(e, f)
    except Exception:
        pass
    raise
