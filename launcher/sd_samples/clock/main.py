"""NTP clock - big real-time clock (NTP sync)"""
# color: #96C83C
# Big clock for Guition ESP32-4848S040C (480x480 ST7701)
# Syncs time via NTP (requires WiFi already connected by launcher).
# Touch screen to exit back to launcher.

import time

try:
    import ntptime
except Exception:
    ntptime = None

try:
    import hw
except Exception:
    hw = None

# When launched by launcher, d/fb are provided in globals.
try:
    d  # noqa: F821
    fb  # noqa: F821
except NameError:
    from esp32_4848s040 import DPI  # type: ignore
    d = DPI()
    fb = d.fbuf

# --- config ------------------------------------------------------------------
TZ_OFFSET_HOURS = 1  # adjust for local timezone (e.g. CET=+1, CEST=+2)
NTP_HOST = "pool.ntp.org"
NTP_RETRIES = 3

# --- colors (RGB565) ---------------------------------------------------------
BLACK = 0x0000
WHITE = 0xFFFF
GREEN = 0x07E0
CYAN = 0x07FF
YELLOW = 0xFFE0
GRAY = 0x8410
RED = 0xF800
DARK = 0x2104

# --- helpers -----------------------------------------------------------------

def draw_big_text(x, y, text, scale, color, bg=BLACK):
    if hw is not None:
        hw.draw_big_text(fb, x, y, text, scale, color, bg)
        return
    try:
        import framebuf
        w = len(text) * 8
        h = 8
        buf = bytearray(w * h * 2)
        tmp = framebuf.FrameBuffer(buf, w, h, framebuf.RGB565)
        tmp.fill(0)
        tmp.text(text, 0, 0, 0xFFFF)
        fb.fill_rect(x, y, w * scale, h * scale, bg)
        for yy in range(h):
            for xx in range(w):
                if tmp.pixel(xx, yy):
                    fb.fill_rect(x + xx * scale, y + yy * scale, scale, scale, color)
    except Exception:
        fb.text(text, x, y, color)


def wifi_connected():
    if hw is not None:
        return hw.wifi_is_connected()
    try:
        import network
        wlan = network.WLAN(network.STA_IF)
        return wlan.active() and wlan.isconnected()
    except Exception:
        return False


def touch_init():
    if hw is not None:
        return hw.touch_init()
    return None


def touch_pressed():
    if hw is not None:
        return hw.touch_read() is not None
    return False


def sync_ntp():
    if ntptime is None:
        return False, "ntptime not available"
    if not wifi_connected():
        return False, "WiFi not connected"
    last = "error"
    for _ in range(NTP_RETRIES):
        try:
            try:
                ntptime.host = NTP_HOST
            except Exception:
                pass
            ntptime.settime()
            return True, "NTP synced (UTC)"
        except Exception as e:
            try:
                last = str(e)
            except Exception:
                last = "sync error"
            time.sleep(1)
    return False, last


def center_x(text, scale, screen_w=480):
    return max(0, (screen_w - len(text) * 8 * scale) // 2)


def format_time(local_t):
    y, mo, d, hh, mm, ss = local_t[0], local_t[1], local_t[2], local_t[3], local_t[4], local_t[5]
    return "%02d:%02d:%02d" % (hh, mm, ss), "%04d-%02d-%02d" % (y, mo, d)


def weekday_name(wd):
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    try:
        return names[wd]
    except Exception:
        return ""


def draw_static():
    fb.fill(BLACK)
    fb.rect(8, 8, 464, 464, CYAN)
    fb.rect(10, 10, 460, 460, CYAN)
    title = "NTP CLOCK"
    draw_big_text(center_x(title, 3), 28, title, 3, WHITE)
    fb.hline(30, 70, 420, DARK)
    fb.text("Touch screen to exit", 150, 440, GRAY)


def main():
    touch_init()
    draw_static()

    fb.text("Syncing NTP...", 40, 90, YELLOW)
    d.show()

    ok, msg = sync_ntp()
    status_color = GREEN if ok else RED
    fb.fill_rect(20, 84, 440, 20, BLACK)
    fb.text(msg[:52], 40, 90, status_color)
    d.show()

    last_shown = None
    last_sync = time.time()

    while True:
        # periodic resync every 6 hours (only if wifi still connected)
        try:
            if ok and time.time() - last_sync > 6 * 3600:
                s_ok, _ = sync_ntp()
                if s_ok:
                    last_sync = time.time()
        except Exception:
            pass

        try:
            t = time.localtime(time.time() + TZ_OFFSET_HOURS * 3600)
        except Exception:
            t = time.localtime()

        time_str, date_str = format_time(t)
        wd = weekday_name(t[6]) if len(t) > 6 else ""

        if time_str != last_shown:
            scale = 7  # 8 chars * 8px * 7 = 448px
            tx = center_x(time_str, scale)
            ty = 170
            fb.fill_rect(20, ty - 10, 440, 8 * scale + 20, BLACK)
            draw_big_text(tx, ty, time_str, scale, CYAN)

            date_line = ("%s  %s" % (date_str, wd)).strip()
            dscale = 3
            dx = center_x(date_line, dscale)
            fb.fill_rect(20, 290, 440, 8 * dscale + 10, BLACK)
            draw_big_text(dx, 295, date_line, dscale, YELLOW)

            tz_label = "UTC%+d" % TZ_OFFSET_HOURS
            fb.fill_rect(20, 350, 440, 20, BLACK)
            fb.text(tz_label, center_x(tz_label, 1), 355, GRAY)

            d.show()
            last_shown = time_str

        # touch to exit
        if touch_pressed():
            t0 = time.ticks_ms()
            while touch_pressed() and time.ticks_diff(time.ticks_ms(), t0) < 500:
                time.sleep_ms(20)
            fb.fill(BLACK)
            fb.text("Exiting clock...", 170, 230, WHITE)
            d.show()
            time.sleep_ms(300)
            return

        time.sleep_ms(200)


try:
    main()
except KeyboardInterrupt:
    pass
except Exception as e:
    try:
        fb.fill(0x0000)
        fb.text("Clock error:", 20, 20, 0xF800)
        fb.text(str(e)[:50], 20, 50, 0xFFFF)
        d.show()
    except Exception:
        pass
    try:
        raise
    except Exception:
        pass
