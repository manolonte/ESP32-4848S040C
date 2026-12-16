# main.py - Program launcher for Guition ESP32-4848S040 (480x480 ST7701)
# Runs on boot: connects WiFi, mounts SD, shows system info, launches /sd/*.py apps.
#
# Requires on device:
#   - esp32_4848s040.py (display driver)
#   - hw.py (shared hardware helpers)
#   - wifi_key (file with "SSID:key")
#   - microSD mounted at /sd containing .py app modules

import gc
import os
import sys
import time

from machine import Pin, SoftI2C

from esp32_4848s040 import DPI
import hw

# --- config ------------------------------------------------------------------
SD_MOUNT = hw.SD_MOUNT
BOARD_NAME = "Guition ESP32-4848S040C"
MCU_NAME = "ESP32-S3 16MB/8MB PSRAM"

# --- backlight (dim/off for battery saving) ----------------------------------
_BL_PIN = 38  # common TFT backlight pin on Guition ESP32-4848S040C
_bl = None
_bl_on = True


def bl_init():
    global _bl
    if _bl is not None:
        return _bl
    try:
        from machine import PWM
        _bl = PWM(Pin(_BL_PIN), freq=5000, duty_u16=65535)
    except Exception:
        _bl = None
    return _bl


def bl_set_brightness(level):
    """level: 0..65535"""
    global _bl_on
    bl_init()
    if _bl is None:
        _bl_on = level > 0
        return
    try:
        _bl.duty_u16(max(0, min(65535, int(level))))
        _bl_on = level > 0
    except Exception:
        pass


def bl_dim():
    bl_set_brightness(0)


def bl_wake():
    bl_set_brightness(65535)

# --- colors (RGB565) ---------------------------------------------------------
rgb = hw.rgb
BLACK = rgb(0, 0, 0)
WHITE = rgb(255, 255, 255)
GREEN = rgb(0, 220, 90)
CYAN = rgb(0, 220, 220)
YELLOW = rgb(255, 220, 0)
GRAY = rgb(160, 160, 160)
DARK = rgb(35, 35, 40)
BLUE = rgb(70, 130, 255)
RED = rgb(255, 80, 80)
ORANGE = rgb(255, 170, 40)
PANEL = rgb(20, 24, 34)
BTN = rgb(40, 90, 170)
BTN_BORDER = rgb(120, 180, 255)

# --- system info -------------------------------------------------------------
def fmt_bytes(n):
    if n >= 1024 * 1024:
        return "%.2f MB" % (n / (1024 * 1024))
    if n >= 1024:
        return "%.1f KB" % (n / 1024)
    return str(n) + " B"


def fs_info(path):
    try:
        s = os.statvfs(path)
        bs = s[1] or s[0]
        total = s[2] * bs
        free = s[3] * bs
        return total, free
    except Exception:
        return None, None


def mem_info():
    gc.collect()
    free = gc.mem_free()
    alloc = gc.mem_alloc() if hasattr(gc, "mem_alloc") else None
    return free, alloc

# --- UI helpers --------------------------------------------------------------
def draw_button(fb, x, y, w, h, label, bg=BTN, border=BTN_BORDER, fg=WHITE):
    fb.fill_rect(x, y, w, h, bg)
    fb.rect(x, y, w, h, border)
    fb.rect(x + 1, y + 1, w - 2, h - 2, border)
    tx = x + max(0, (w - len(label) * 8) // 2)
    ty = y + max(0, (h - 8) // 2)
    fb.text(label, tx, ty, fg)


def in_rect(x, y, rx, ry, rw, rh):
    return rx <= x < rx + rw and ry <= y < ry + rh


def _parse_hex_color(s):
    s = (s or "").strip().lower()
    if s.startswith("#"):
        s = s[1:]
    if s.startswith("0x"):
        s = s[2:]
    if len(s) != 6:
        return None
    try:
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
        return r, g, b
    except Exception:
        return None


def _color_from_rgb(rgbv):
    r, g, b = rgbv
    bg = rgb(r, g, b)
    # lighter border
    border = rgb(min(255, r + 70), min(255, g + 70), min(255, b + 70))
    return bg, border


def app_colors(name, color_rgb=None):
    # Prefer explicit per-app color (from pydoc/header metadata).
    if color_rgb:
        return _color_from_rgb(color_rgb)
    # Fallback deterministic palette.
    palette = [
        (180, 60, 60), (60, 140, 70), (50, 90, 180), (170, 120, 30),
        (130, 60, 160), (30, 150, 150), (170, 70, 120), (80, 110, 40),
        (180, 90, 40), (40, 110, 170), (120, 50, 50), (60, 120, 110),
    ]
    h = 2166136261
    for ch in str(name):
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return _color_from_rgb(palette[h % len(palette)])


def center_text(fb, text, y, color):
    x = max(0, (480 - len(text) * 8) // 2)
    fb.text(text, x, y, color)

# --- SD app discovery --------------------------------------------------------
def read_app_meta(path):
    """Return (desc, color_rgb) from app main.py header."""
    desc = ""
    color_rgb = None
    try:
        with open(path) as f:
            lines = []
            for _ in range(8):
                line = f.readline()
                if not line:
                    break
                lines.append(line.rstrip("\n").rstrip("\r"))
        # description
        if lines:
            l1 = lines[0].strip()
            for q in ('"""', "'''"):
                if l1.startswith(q):
                    rest = l1[3:]
                    if rest.endswith(q) and len(rest) >= 3:
                        desc = rest[:-3].strip()
                    else:
                        parts = [rest]
                        for s in lines[1:]:
                            ss = s.strip()
                            if q in ss:
                                parts.append(ss.split(q)[0])
                                break
                            parts.append(ss)
                        desc = " ".join(p.strip() for p in parts if p.strip()).strip()
                    break
            if not desc:
                if l1.startswith("#"):
                    # allow "# Title" but skip "# color:"
                    if not l1.lower().startswith("# color:"):
                        desc = l1.lstrip("#").strip()
                else:
                    desc = l1[:60]
        # color
        for s in lines:
            ls = s.strip().lower()
            if ls.startswith("# color:") or ls.startswith("color:"):
                val = s.split(":", 1)[1].strip()
                # allow "# color: #rrggbb" or "color: rrggbb"
                color_rgb = _parse_hex_color(val.split()[0])
                if color_rgb:
                    break
    except Exception:
        pass
    return desc, color_rgb


def _rgb_to_hex(rgbv):
    return "%02X%02X%02X" % (rgbv[0], rgbv[1], rgbv[2])


def ensure_app_color(path, name, used_rgbs):
    """Assign and persist a color in app main.py header if missing."""
    palette = [
        (230, 70, 70), (70, 170, 90), (70, 120, 230), (240, 170, 40),
        (170, 80, 210), (40, 190, 190), (240, 120, 70), (140, 200, 60),
        (230, 90, 160), (80, 160, 230), (190, 120, 60), (90, 210, 160),
    ]
    # pick first unused palette color; fallback by hash
    chosen = None
    for c in palette:
        if c not in used_rgbs:
            chosen = c
            break
    if chosen is None:
        h = 2166136261
        for ch in str(name):
            h ^= ord(ch)
            h = (h * 16777619) & 0xFFFFFFFF
        chosen = palette[h % len(palette)]

    try:
        with open(path) as f:
            content = f.read()
        if "color:" in content.lower()[:400]:
            return None
        color_line = "# color: #%s" % _rgb_to_hex(chosen)
        lines = content.split("\n")
        insert_at = 1 if lines else 0
        l0 = lines[0].strip() if lines else ""
        for q in ('"""', "'''"):
            if l0.startswith(q):
                rest = l0[3:]
                if rest.endswith(q) and len(rest) >= 3:
                    insert_at = 1  # one-line docstring
                else:
                    # multiline docstring: insert after closing line
                    insert_at = 1
                    for i in range(1, min(len(lines), 20)):
                        if q in lines[i]:
                            insert_at = i + 1
                            break
                break
        if l0.startswith("#") and not l0.lower().startswith("# color:"):
            insert_at = 1
        lines.insert(insert_at, color_line)
        with open(path, "w") as f:
            f.write("\n".join(lines))
        return chosen
    except Exception:
        return None


def list_sd_programs():
    """Discover runnable apps as directories under /sd containing main.py."""
    programs = []
    if not hw.sd_is_mounted():
        return programs
    used_rgbs = []
    try:
        for ent in os.ilistdir(SD_MOUNT):
            name = ent[0]
            typ = ent[1] if len(ent) > 1 else 0
            # directory entries may be 0x4000 or have type info; be permissive
            is_dir = typ == 0x4000
            if not is_dir:
                # some ports may not report type; try stat
                try:
                    st = os.stat(SD_MOUNT + "/" + name)
                    is_dir = (st[0] & 0x4000) != 0
                except Exception:
                    is_dir = False
            if not is_dir:
                continue
            app_dir = SD_MOUNT + "/" + name
            path = app_dir + "/main.py"
            try:
                os.stat(path)
            except Exception:
                continue
            desc, color_rgb = read_app_meta(path)
            if not color_rgb:
                assigned = ensure_app_color(path, name, used_rgbs)
                if assigned:
                    color_rgb = assigned
                    # re-read desc in case format odd; keep old desc
            if color_rgb:
                used_rgbs.append(color_rgb)
            desc = desc or name
            programs.append({"name": name, "path": path, "dir": app_dir, "desc": desc, "color": color_rgb})
    except Exception:
        pass
    # sort by directory name
    programs.sort(key=lambda p: p["name"].lower())
    return programs

# --- screens -----------------------------------------------------------------
def draw_main_screen(d, fb, ip_text):
    fb.fill(BLACK)
    fb.rect(8, 8, 464, 464, CYAN)
    fb.rect(10, 10, 460, 460, CYAN)
    center_text(fb, "ESP32 LAUNCHER", 24, WHITE)
    center_text(fb, BOARD_NAME, 44, GREEN)
    fb.hline(30, 70, 420, DARK)

    gc_free, gc_alloc = mem_info()
    flash_total, flash_free = fs_info("/")
    sd_total, sd_free = fs_info(SD_MOUNT) if hw.sd_is_mounted() else (None, None)

    # MicroPython / ESP-IDF versions
    mpy_ver = "?"
    idf_ver = "?"
    try:
        u = os.uname()
        mpy_ver = getattr(u, "release", "") or getattr(u, "version", "") or "?"
        ver = getattr(u, "version", "") or ""
        # Try to extract ESP-IDF version if present
        if "ESP-IDF" in ver:
            part = ver.split("ESP-IDF", 1)[1].strip()
            idf_ver = part.split()[0] if part else ver
        elif "v" in ver and "idf" in ver.lower():
            idf_ver = ver
        else:
            # On some builds version contains MPY build; keep a compact fallback
            # Check sys.implementation if available
            try:
                vi = sys.implementation.version
                mpy_ver = "%d.%d.%d" % (vi[0], vi[1], vi[2])
            except Exception:
                pass
            idf_ver = ver or "?"
    except Exception:
        pass
    if len(mpy_ver) > 24:
        mpy_ver = mpy_ver[:24]
    if len(idf_ver) > 24:
        idf_ver = idf_ver[:24]

    lines = [
        ("Board:", MCU_NAME, YELLOW),
        ("MPY:", mpy_ver, GREEN),
        ("IDF:", idf_ver, GREEN),
        ("IP:", ip_text or "unknown", CYAN),
        ("WiFi:", ("connected" if hw.wifi_is_connected() else "not connected"), WHITE),
        ("Mem free:", fmt_bytes(gc_free), GREEN),
        ("Mem used:", (fmt_bytes(gc_alloc) if gc_alloc is not None else "n/a"), WHITE),
        ("Flash free:", (fmt_bytes(flash_free) if flash_free is not None else "n/a"), WHITE),
        ("Flash size:", (fmt_bytes(flash_total) if flash_total is not None else "n/a"), WHITE),
        ("SD card:", hw.sd_status_text(), ORANGE),
        ("SD free:", (fmt_bytes(sd_free) if sd_free is not None else "n/a"), ORANGE),
        ("SD size:", (fmt_bytes(sd_total) if sd_total is not None else "n/a"), ORANGE),
    ]

    y = 90
    for label, value, color in lines:
        fb.text(label, 36, y, GRAY)
        fb.text(str(value), 170, y, color)
        y += 24

    # buttons
    menu_btn = (40, 400, 190, 52)
    dim_btn = (250, 400, 190, 52)
    draw_button(fb, *menu_btn, "OPEN MENU", BTN, BTN_BORDER, WHITE)
    draw_button(fb, *dim_btn, "DIM SCREEN", rgb(60, 60, 90), rgb(150, 150, 200), WHITE)
    fb.text("Menu: open apps | Dim: screen off (touch to wake)", 40, 370, GRAY)
    d.show()
    return menu_btn, dim_btn


def draw_menu_screen(d, fb, programs, page=0, per_page=6):
    fb.fill(PANEL)
    center_text(fb, "APP MENU (/sd)", 20, WHITE)
    center_text(fb, "Select a Python app from SD card", 42, GRAY)
    fb.hline(30, 64, 420, CYAN)

    total = len(programs)
    start = page * per_page
    items = programs[start:start + per_page]
    btns = []

    if not hw.sd_is_mounted():
        center_text(fb, "SD card not mounted", 160, RED)
        center_text(fb, "Insert card and reset", 186, GRAY)
    elif total == 0:
        center_text(fb, "No apps found in /sd", 160, RED)
        center_text(fb, "Copy app dirs with main.py to SD", 186, GRAY)
    else:
        # Two-column layout
        cols = 2
        col_w = 210
        col_gap = 20
        x0 = 20
        y0 = 86
        bh = 74
        row_gap = 14
        for i, app in enumerate(items):
            idx = start + i
            row = i // cols
            col = i % cols
            bx = x0 + col * (col_w + col_gap)
            by = y0 + row * (bh + row_gap)
            label = app["desc"][:20] or app["name"]
            bg, border = app_colors(app.get("name") or label, app.get("color"))
            draw_button(fb, bx, by, col_w, bh, label, bg, border, WHITE)
            fb.text(app["name"][:18], bx + 6, by + 56, GRAY)
            btns.append((bx, by, col_w, bh, idx))

    # navigation/buttons
    draw_button(fb, 30, 410, 120, 44, "BACK", rgb(60, 60, 70), GRAY, WHITE)
    draw_button(fb, 180, 410, 120, 44, "REFRESH", rgb(40, 80, 60), rgb(90, 180, 120), WHITE)
    draw_button(fb, 330, 410, 60, 44, "<", rgb(50, 50, 70), GRAY, WHITE)
    draw_button(fb, 400, 410, 50, 44, ">", rgb(50, 50, 70), GRAY, WHITE)
    d.show()
    return btns, total


def show_message(d, fb, title, lines, color=WHITE):
    fb.fill(BLACK)
    center_text(fb, title, 30, color)
    y = 80
    for line in lines[:14]:
        fb.text(str(line)[:52], 24, y, WHITE)
        y += 24
    d.show()


def run_program(d, fb, app):
    show_message(d, fb, "RUNNING APP", [app["name"], "", app.get("desc", ""), "", "Please wait..."], GREEN)
    path = app["path"]
    app_dir = app.get("dir") or ""
    old_cwd = None
    try:
        try:
            old_cwd = os.getcwd()
        except Exception:
            old_cwd = None
        if app_dir:
            try:
                os.chdir(app_dir)
            except Exception:
                pass
        with open(path) as f:
            code = f.read()
        g = {
            "__name__": "__main__",
            "__file__": path,
            "__app_dir__": app_dir,
            "d": d,
            "fb": fb,
            "DPI": DPI,
            "Pin": Pin,
            "SoftI2C": SoftI2C,
            "os": os,
            "sys": sys,
            "time": time,
            "gc": gc,
            "hw": hw,
        }
        exec(code, g)
        return True, "Finished"
    except Exception as e:
        err_name = type(e).__name__
        err_msg = ""
        try:
            err_msg = str(e)
        except Exception:
            err_msg = "error"
        # Show detailed error on screen so failures are visible (not black screen).
        try:
            fb.fill(BLACK)
            center_text(fb, "APP ERROR", 20, RED)
            fb.text(app.get("name", "")[:52], 20, 50, YELLOW)
            fb.text(err_name[:52], 20, 80, ORANGE)
            y = 104
            msg = err_msg
            while msg and y < 420:
                fb.text(msg[:52], 20, y, WHITE)
                msg = msg[52:]
                y += 20
            fb.text("Touch to return to menu", 100, 450, GRAY)
            d.show()
            hw.touch_wait(timeout_ms=20000)
        except Exception:
            pass
        return False, (err_name + ": " + err_msg)[:120]
    finally:
        try:
            if old_cwd:
                os.chdir(old_cwd)
        except Exception:
            pass


def menu_loop(d, fb):
    page = 0
    per_page = 6
    programs = list_sd_programs()
    while True:
        btns, total = draw_menu_screen(d, fb, programs, page=page, per_page=per_page)
        max_page = max(0, (total - 1) // per_page)
        p = hw.touch_wait(timeout_ms=30000)
        if p is None:
            # refresh periodically
            programs = list_sd_programs()
            continue
        x, y = p
        # nav
        if in_rect(x, y, 30, 410, 120, 44):
            return  # back
        if in_rect(x, y, 180, 410, 120, 44):
            programs = list_sd_programs()
            page = 0
            continue
        if in_rect(x, y, 330, 410, 60, 44):
            page = max(0, page - 1)
            continue
        if in_rect(x, y, 400, 410, 50, 44):
            page = min(max_page, page + 1)
            continue
        # app buttons
        for (bx, by, bw, bh, idx) in btns:
            if in_rect(x, y, bx, by, bw, bh):
                if 0 <= idx < len(programs):
                    ok, msg = run_program(d, fb, programs[idx])
                    if ok:
                        show_message(d, fb, "APP FINISHED", [programs[idx]["name"], "", msg, "", "Touch to return to menu"], GREEN)
                        hw.touch_wait(timeout_ms=15000)
                    # on error, run_program already showed details and waited for touch
                    programs = list_sd_programs()
                break


def main():
    # Connect WiFi before display init to avoid RGB/WiFi + SPI conflicts on boot.
    ip_text = hw.wifi_connect()

    d = DPI()
    fb = d.fbuf
    bl_init()
    bl_wake()
    hw.touch_init()
    hw.mount_sd()
    menu_btn, dim_btn = draw_main_screen(d, fb, ip_text)

    while True:
        p = hw.touch_wait(timeout_ms=500)
        if p is None:
            continue
        x, y = p
        if in_rect(x, y, *menu_btn):
            menu_loop(d, fb)
            try:
                hw.mount_sd()
            except Exception:
                pass
            ip_now = hw.wifi_ip()
            if ip_now != "not connected":
                ip_text = ip_now
            menu_btn, dim_btn = draw_main_screen(d, fb, ip_text)
        elif in_rect(x, y, *dim_btn):
            # Dim/off screen for battery saving; wake on next touch.
            fb.fill(BLACK)
            d.show()
            bl_dim()
            # wait for any touch to wake
            hw.touch_wait(timeout_ms=None)
            bl_wake()
            menu_btn, dim_btn = draw_main_screen(d, fb, ip_text)


try:
    main()
except KeyboardInterrupt:
    pass
except Exception as e:
    try:
        with open("launcher_error.log", "w") as f:
            sys.print_exception(e, f)
    except Exception:
        pass
    # Show boot/runtime error on screen instead of leaving black screen.
    try:
        from esp32_4848s040 import DPI as _DPI
        _d = _DPI()
        _fb = _d.fbuf
        _fb.fill(0x0000)
        _fb.text("Launcher error:", 10, 10, 0xF800)
        en = type(e).__name__
        em = str(e)
        _fb.text(en[:52], 10, 30, 0xFD20)
        y = 50
        msg = em
        while msg and y < 460:
            _fb.text(msg[:52], 10, y, 0xFFFF)
            msg = msg[52:]
            y += 20
        _d.show()
    except Exception:
        pass
    raise
