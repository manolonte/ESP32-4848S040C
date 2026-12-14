# hw.py - Shared hardware helpers for Guition ESP32-4848S040C
# Common functions for launcher and SD apps (WiFi, SD, touch, text).
# Safe to import from device flash (/hw.py).

import os
import time

try:
    import network
except Exception:
    network = None

try:
    from machine import Pin, SDCard, SoftI2C
except Exception:
    Pin = None
    SDCard = None
    SoftI2C = None

# --- config ------------------------------------------------------------------
WIFI_KEY_PATH = "wifi_key"
SD_MOUNT = "/sd"
SD_SLOT = 2
SD_SCK, SD_MOSI, SD_MISO, SD_CS = 48, 47, 41, 42
TOUCH_SCL, TOUCH_SDA = 45, 19
TOUCH_ADDRS = (0x5D, 0x14)

# --- state -------------------------------------------------------------------
_sdcard = None
_sd_ok = False
_i2c = None
_touch_addr = None


# --- colors / text -----------------------------------------------------------
def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def draw_big_text(fb, x, y, text, scale, color, bg=0x0000):
    """Draw scaled 8x8 built-in font text onto an RGB565 framebuf."""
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
        try:
            fb.fill_rect(x, y, len(text) * 8, 8, bg)
            fb.text(text, x, y, color)
        except Exception:
            pass


# --- SD card -----------------------------------------------------------------
def sd_is_mounted():
    return _sd_ok


def mount_sd():
    """Mount SD card at /sd. Reuses existing SDCard object to avoid SPI re-init."""
    global _sdcard, _sd_ok
    try:
        if _sdcard is not None:
            try:
                os.umount(SD_MOUNT)
            except Exception:
                pass
            try:
                os.mount(_sdcard, SD_MOUNT)
                _sd_ok = True
                return True
            except Exception:
                # fall through to recreate card object
                pass

        # Try APIs in order: old Pin-based, old int-based, new SPI.Bus API.
        _sdcard = None
        try:
            _sdcard = SDCard(slot=SD_SLOT, sck=SD_SCK, mosi=SD_MOSI,
                             miso=SD_MISO, cs=SD_CS)
        except Exception:
            try:
                _sdcard = SDCard(slot=SD_SLOT, sck=Pin(SD_SCK), mosi=Pin(SD_MOSI),
                                 miso=Pin(SD_MISO), cs=Pin(SD_CS))
            except Exception:
                _sdcard = None
        if _sdcard is None:
            # Newer MicroPython/lvgl_micropython SPI API.
            try:
                from machine import SPI
                bus = SPI.Bus(host=2, sck=SD_SCK, mosi=SD_MOSI, miso=SD_MISO)
                _sdcard = SDCard(spi_bus=bus, cs=SD_CS)
            except Exception:
                # Last resort: slot-only (board-default pins)
                _sdcard = SDCard(slot=SD_SLOT)

        try:
            os.mkdir(SD_MOUNT)
        except Exception:
            pass
        try:
            os.umount(SD_MOUNT)
        except Exception:
            pass
        os.mount(_sdcard, SD_MOUNT)
        _sd_ok = True
        return True
    except Exception:
        _sd_ok = False
        # keep _sdcard if it existed; may still be usable later
        return False


def sd_status_text():
    return "mounted" if _sd_ok else "not mounted"


# --- WiFi --------------------------------------------------------------------
def load_wifi_key(path=WIFI_KEY_PATH):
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


def wifi_ip():
    try:
        if network is None:
            return "no network"
        wlan = network.WLAN(network.STA_IF)
        if wlan.active() and wlan.isconnected():
            return wlan.ifconfig()[0]
    except Exception:
        pass
    return "not connected"


def wifi_is_connected():
    ip = wifi_ip()
    return ip not in ("not connected", "no network", "")


def wifi_connect(timeout_ms=10000, attempts=3, key_path=WIFI_KEY_PATH):
    """Connect WiFi using SSID:key from key_path. Keeps existing connection."""
    ssid, pwd = load_wifi_key(key_path)
    if not ssid:
        return "no wifi_key"
    if network is None:
        return "no network"
    wlan = network.WLAN(network.STA_IF)
    last_err = "not connected"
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
                try:
                    wlan.active(False)
                    time.sleep_ms(500)
                    wlan.active(True)
                    time.sleep_ms(300)
                    wlan.connect(ssid, pwd)
                except Exception:
                    last_err = "error"
                    time.sleep_ms(500)
                    continue
            t0 = time.ticks_ms()
            while not wlan.isconnected() and time.ticks_diff(time.ticks_ms(), t0) < timeout_ms:
                time.sleep_ms(250)
            if wlan.isconnected():
                return wlan.ifconfig()[0]
            last_err = "not connected"
        except Exception:
            last_err = "error"
        time.sleep_ms(500)
    try:
        wlan.active(False)
    except Exception:
        pass
    return last_err


# --- touch (GT911) -----------------------------------------------------------
def touch_init():
    global _i2c, _touch_addr
    try:
        # Pre-init GPIOs so patched firmware can detach USB-JTAG from GPIO19/20,
        # and give the GT911 a clean I2C bus state.
        try:
            scl = Pin(TOUCH_SCL, Pin.OUT, value=1)
            sda = Pin(TOUCH_SDA, Pin.OUT, value=1)
            time.sleep_ms(5)
            sda.value(0)
            time.sleep_ms(1)
            scl.value(0)
            time.sleep_ms(1)
            scl.value(1)
            time.sleep_ms(1)
            sda.value(1)
            time.sleep_ms(5)
        except Exception:
            pass
        _i2c = SoftI2C(scl=Pin(TOUCH_SCL), sda=Pin(TOUCH_SDA), freq=100000)
        devices = _i2c.scan()
        for addr in TOUCH_ADDRS:
            if addr in devices:
                try:
                    prod = _i2c.readfrom_mem(addr, 0x8140, 4, addrsize=16)
                    if prod[:3] == b"911":
                        _touch_addr = addr
                        return _touch_addr
                except Exception:
                    pass
        _touch_addr = 0x5D if 0x5D in devices else (0x14 if 0x14 in devices else None)
        return _touch_addr
    except Exception:
        _i2c = None
        _touch_addr = None
        return None


def touch_read():
    """Return (x,y) for a valid touch point, else None."""
    if _i2c is None or _touch_addr is None:
        return None
    try:
        status = _i2c.readfrom_mem(_touch_addr, 0x814E, 1, addrsize=16)[0]
        if status & 0x80:
            points = status & 0x0F
            if 1 <= points <= 5:
                p = _i2c.readfrom_mem(_touch_addr, 0x814F, 8, addrsize=16)
                _i2c.writeto_mem(_touch_addr, 0x814E, b"\x00", addrsize=16)
                track_id = p[0]
                x = p[1] | (p[2] << 8)
                y = p[3] | (p[4] << 8)
                if track_id <= 5 and (x != 0 or y != 0) and 0 <= x < 480 and 0 <= y < 480:
                    return (x, y)
            else:
                _i2c.writeto_mem(_touch_addr, 0x814E, b"\x00", addrsize=16)
    except Exception:
        pass
    return None


def touch_wait(timeout_ms=None, poll_ms=30):
    """Wait for a tap and return (x,y), or None on timeout."""
    start = time.ticks_ms()
    while True:
        p = touch_read()
        if p is not None:
            while touch_read() is not None:
                time.sleep_ms(20)
            time.sleep_ms(80)
            return p
        if timeout_ms is not None and time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
            return None
        time.sleep_ms(poll_ms)


def sync_ntp(host="pool.ntp.org", retries=3, tz_offset_hours=0):
    """Sync RTC via NTP (UTC) when WiFi is connected.

    Returns (ok, message). tz_offset_hours is only informational in message;
    callers should apply TZ offset when displaying local time.
    """
    try:
        import ntptime
    except Exception:
        return False, "ntptime not available"
    if not wifi_is_connected():
        return False, "WiFi not connected"
    last = "error"
    for _ in range(retries):
        try:
            try:
                ntptime.host = host
            except Exception:
                pass
            ntptime.settime()
            return True, "NTP synced"
        except Exception as e:
            try:
                last = str(e)
            except Exception:
                last = "sync error"
            time.sleep(1)
    return False, last
