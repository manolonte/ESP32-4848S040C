"""Weather - current weather and forecast"""
# color: #3C8CE6
# Weather app for Guition ESP32-4848S040C (480x480 ST7701)
# Uses OpenWeatherMap (HTTP) and shows current + next-hours forecast.

import sys
import time
import os
import gc

try:
    import ujson as json
except Exception:
    try:
        import json
    except Exception:
        json = None

try:
    import usocket as socket
except Exception:
    try:
        import socket
    except Exception:
        socket = None

try:
    import ussl as ssl
except Exception:
    try:
        import ssl
    except Exception:
        ssl = None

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

# --- config / colors ---------------------------------------------------------
BLACK = 0x0000
WHITE = 0xFFFF
GREEN = 0x07E0
RED = 0xF800
CYAN = 0x07FF
YELLOW = 0xFFE0
ORANGE = hw.rgb(255, 140, 0) if hw else 0xFD20
GRAY = 0x8410
DARK = 0x1082
BLUE = hw.rgb(80, 140, 255) if hw else 0x001F
LIGHT_BLUE = hw.rgb(120, 180, 255) if hw else 0x5D9F

KEY_PATHS = (
    ".openweathermap_key",
    "/sd/.openweathermap_key",
    "/.openweathermap_key",
    "/sd/weather/.openweathermap_key",
    "../.openweathermap_key",
)
CFG_PATHS = ("weather.cfg", "/sd/weather/weather.cfg")
LOCATIONS = [
    ("Madrid", "q=Madrid,ES"),
    ("Tomares", "q=Tomares,ES"),
    ("Granada", "q=Granada,ES"),
    ("Chiclana", "q=Chiclana de la Frontera,ES"),
]
DEFAULT_LOCATION = LOCATIONS[0][1]

API_HOST = "api.openweathermap.org"


def rgb(r, g, b):
    if hw:
        return hw.rgb(r, g, b)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def draw_big(x, y, text, scale, color, bg=BLACK):
    if hw:
        hw.draw_big_text(fb, x, y, text, scale, color, bg)
    else:
        fb.text(text, x, y, color)


def center_text(text, y, color, bg=BLACK, scale=1):
    w = len(text) * 8 * scale
    x = max(0, (480 - w) // 2)
    draw_big(x, y, text, scale, color, bg)


def touch_init():
    if hw:
        return hw.touch_init()
    return None


def wait_tap(timeout_ms=None):
    if hw:
        return hw.touch_wait(timeout_ms=timeout_ms)
    return None


def read_first_existing(paths):
    for p in paths:
        try:
            with open(p) as f:
                return f.read().strip(), p
        except Exception:
            pass
    return "", ""


def load_api_key():
    # Also try app dir / sd common names
    paths = list(KEY_PATHS)
    try:
        app_dir = globals().get("__app_dir__") or os.getcwd()
        paths.insert(0, app_dir + "/.openweathermap_key")
    except Exception:
        pass
    val, _ = read_first_existing(paths)
    # allow formats: just key, or key=..., or OPENWEATHERMAP_KEY=...
    if "=" in val and " " not in val.split("=", 1)[0]:
        val = val.split("=", 1)[1].strip()
    return val.strip()


def load_location():
    paths = list(CFG_PATHS)
    try:
        app_dir = globals().get("__app_dir__") or os.getcwd()
        paths.insert(0, app_dir + "/weather.cfg")
    except Exception:
        pass
    val, _ = read_first_existing(paths)
    if not val:
        return DEFAULT_LOCATION
    # accept full query like q=Madrid,ES or lat=..&lon=..
    for line in val.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("q=") or line.startswith("lat=") or line.startswith("id=") or line.startswith("zip="):
            return line
        if "=" not in line:
            # bare city name
            return "q=" + line
        # key=value config style
        if line.lower().startswith("location="):
            return line.split("=", 1)[1].strip() or DEFAULT_LOCATION
        if line.lower().startswith("city="):
            return "q=" + line.split("=", 1)[1].strip()
    return DEFAULT_LOCATION


def location_name(query):
    for name, q in LOCATIONS:
        if q == query:
            return name
    if query.startswith("q="):
        return query[2:].split(",", 1)[0]
    return query


def next_location(query):
    for i, (_name, q) in enumerate(LOCATIONS):
        if q == query:
            return LOCATIONS[(i + 1) % len(LOCATIONS)]
    return LOCATIONS[0]


def save_location(query):
    paths = []
    try:
        app_dir = globals().get("__app_dir__") or os.getcwd()
        paths.append(app_dir + "/weather.cfg")
    except Exception:
        pass
    paths.extend(["/sd/weather/weather.cfg", "weather.cfg"])
    for p in paths:
        try:
            with open(p, "w") as f:
                f.write("location=" + query + "\n")
            return p
        except Exception:
            pass
    return ""


def url_encode_query(s):
    # minimal encoder for spaces/commas already safe enough in query values
    out = ""
    for ch in s:
        o = ord(ch)
        if ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch in "-_.~,=&":
            out += ch
        elif ch == " ":
            out += "%20"
        else:
            out += "%%%02X" % o
    return out


def http_get_json(host, path, timeout_s=8):
    if socket is None:
        raise RuntimeError("no socket")
    if json is None:
        raise RuntimeError("no json")
    addr = socket.getaddrinfo(host, 80)[0][-1]
    s = socket.socket()
    s.settimeout(timeout_s)
    try:
        s.connect(addr)
        req = (
            "GET %s HTTP/1.0\r\n"
            "Host: %s\r\n"
            "User-Agent: esp32-weather/1.0\r\n"
            "Accept: application/json\r\n"
            "Connection: close\r\n\r\n"
        ) % (path, host)
        s.send(req.encode())
        data = b""
        while True:
            chunk = s.recv(1024)
            if not chunk:
                break
            data += chunk
            if len(data) > 65536:
                break
    finally:
        try:
            s.close()
        except Exception:
            pass
    sep = b"\r\n\r\n"
    i = data.find(sep)
    if i < 0:
        raise RuntimeError("bad http response")
    status_line = data[:data.find(b"\r\n")].decode("latin-1", "ignore")
    body = data[i + 4:]
    # handle chunked transfer (just in case)
    headers = data[:i].decode("latin-1", "ignore").lower()
    if "transfer-encoding: chunked" in headers:
        body = dechunk(body)
    if " 200 " not in status_line and not status_line.endswith(" 200"):
        # try to parse error json for message
        msg = status_line
        try:
            j = json.loads(body)
            if isinstance(j, dict) and j.get("message"):
                msg = str(j.get("message"))
        except Exception:
            try:
                msg = body[:120].decode("utf-8", "ignore")
            except Exception:
                pass
        raise RuntimeError(msg[:120])
    return json.loads(body)


def dechunk(b):
    out = b""
    i = 0
    while True:
        j = b.find(b"\r\n", i)
        if j < 0:
            return out
        line = b[i:j].split(b";", 1)[0]
        try:
            n = int(line, 16)
        except Exception:
            return out
        i = j + 2
        if n == 0:
            return out
        out += b[i:i + n]
        i = i + n + 2


def fetch_weather(api_key, location_query):
    q = url_encode_query(location_query)
    base = "/data/2.5"
    cur_path = "%s/weather?%s&units=metric&appid=%s" % (base, q, url_encode_query(api_key))
    fc_path = "%s/forecast?%s&units=metric&cnt=8&appid=%s" % (base, q, url_encode_query(api_key))
    current = http_get_json(API_HOST, cur_path, timeout_s=10)
    gc.collect()
    forecast = http_get_json(API_HOST, fc_path, timeout_s=10)
    return current, forecast


# --- UI ----------------------------------------------------------------------
def weather_kind(weather_main, weather_id=None):
    m = (weather_main or "").lower()
    wid = int(weather_id or 0)
    if wid >= 200 and wid < 600:
        if wid < 300:
            return "storm"
        return "rain"
    if wid >= 600 and wid < 700:
        return "snow"
    if wid >= 700 and wid < 800:
        return "fog"
    if wid == 800:
        return "sun"
    if wid > 800:
        return "cloud"
    if "rain" in m or "drizzle" in m or "thunder" in m:
        return "rain"
    if "snow" in m:
        return "snow"
    if "cloud" in m:
        return "cloud"
    if "clear" in m:
        return "sun"
    return "cloud"


def _fill_circle(cx, cy, r, color):
    r2 = r * r
    for dy in range(-r, r + 1):
        dx = int((r2 - dy * dy) ** 0.5)
        fb.hline(cx - dx, cy + dy, dx * 2 + 1, color)


def draw_weather_icon(x, y, kind, scale=1):
    # simple pixel/block icon
    if kind == "sun":
        r = 9 * scale
        cx, cy = x + 20 * scale, y + 18 * scale
        # rays placed on a circle (12 directions) to avoid square alignment
        ray_r = r + 4 * scale
        dirs = (
            (100, 0), (87, 50), (50, 87), (0, 100),
            (-50, 87), (-87, 50), (-100, 0), (-87, -50),
            (-50, -87), (0, -100), (50, -87), (87, -50),
        )
        for dx100, dy100 in dirs:
            x1 = cx + (dx100 * ray_r) // 100
            y1 = cy + (dy100 * ray_r) // 100
            if scale <= 1:
                fb.pixel(x1, y1, YELLOW)
            else:
                _fill_circle(x1, y1, max(1, scale), YELLOW)
        # rounded center
        _fill_circle(cx, cy, r, YELLOW)
        inner = r - 3 * scale
        if inner > 0:
            _fill_circle(cx, cy, inner, ORANGE)
    elif kind in ("cloud", "fog"):
        c = LIGHT_BLUE if kind == "fog" else WHITE
        fb.fill_rect(x + 6 * scale, y + 18 * scale, 28 * scale, 10 * scale, c)
        fb.fill_rect(x + 10 * scale, y + 12 * scale, 10 * scale, 8 * scale, c)
        fb.fill_rect(x + 18 * scale, y + 9 * scale, 12 * scale, 11 * scale, c)
        if kind == "fog":
            for i in range(3):
                yy = y + (31 + i * 4) * scale
                fb.fill_rect(x + 6 * scale, yy, 28 * scale, scale, GRAY)
    elif kind in ("rain", "storm"):
        fb.fill_rect(x + 6 * scale, y + 14 * scale, 28 * scale, 10 * scale, WHITE)
        fb.fill_rect(x + 10 * scale, y + 8 * scale, 10 * scale, 8 * scale, WHITE)
        fb.fill_rect(x + 18 * scale, y + 5 * scale, 12 * scale, 11 * scale, WHITE)
        for i in range(4):
            rx = x + (10 + i * 6) * scale
            ry = y + (27 + (i % 2) * 3) * scale
            fb.fill_rect(rx, ry, 2 * scale, 5 * scale, BLUE)
        if kind == "storm":
            fb.fill_rect(x + 22 * scale, y + 26 * scale, 2 * scale, 5 * scale, YELLOW)
            fb.fill_rect(x + 20 * scale, y + 31 * scale, 4 * scale, 2 * scale, YELLOW)
    elif kind == "snow":
        fb.fill_rect(x + 6 * scale, y + 14 * scale, 28 * scale, 10 * scale, WHITE)
        fb.fill_rect(x + 10 * scale, y + 8 * scale, 10 * scale, 8 * scale, WHITE)
        fb.fill_rect(x + 18 * scale, y + 5 * scale, 12 * scale, 11 * scale, WHITE)
        for i in range(3):
            sx = x + (11 + i * 8) * scale
            sy = y + 30 * scale
            fb.fill_rect(sx, sy, 2 * scale, 2 * scale, CYAN)
            fb.fill_rect(sx - scale, sy + scale, 4 * scale, 1 * scale, CYAN)
    else:
        fb.fill_rect(x + 8 * scale, y + 12 * scale, 24 * scale, 16 * scale, GRAY)


def fmt_temp(v):
    try:
        return "%dC" % int(round(float(v)))
    except Exception:
        return "?C"


def short_weather(desc, main=""):
    d = (desc or "").strip()
    dl = d.lower()
    # compact labels for small forecast columns
    table = {
        "broken clouds": "broken cld",
        "scattered clouds": "scatt cld",
        "overcast clouds": "overcast",
        "few clouds": "few clouds",
        "clear sky": "clear",
        "light rain": "light rain",
        "moderate rain": "mod rain",
        "heavy intensity rain": "heavy rain",
        "very heavy rain": "heavy rain",
        "light intensity drizzle": "drizzle",
        "drizzle": "drizzle",
        "thunderstorm": "storm",
    }
    if dl in table:
        return table[dl]
    if dl.endswith(" clouds"):
        return dl[:-7].strip() + " cld"
    if dl.endswith(" rain"):
        return dl[:-5].strip() + " rain"
    return d


def fmt_time_hhmm(ts, tz_offset=0):
    try:
        t = int(ts) + int(tz_offset)
        # localtime expects seconds; on device epoch is OK
        tm = time.localtime(t)
        # if ts looks like epoch seconds, use it
        if int(ts) > 100000:
            tm = time.localtime(int(ts) + int(tz_offset))
        return "%02d:%02d" % (tm[3], tm[4])
    except Exception:
        return "--:--"


def _local_date(ts, tz_offset=0):
    try:
        tm = time.localtime(int(ts) + int(tz_offset))
        return (tm[0], tm[1], tm[2])
    except Exception:
        return None


def _weekday_short(ts, tz_offset=0):
    names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    try:
        tm = time.localtime(int(ts) + int(tz_offset))
        return names[tm[6]]
    except Exception:
        return "---"


def build_daily_forecast(items, tz_offset=0, max_days=5):
    # Aggregate 3h forecast items into daily summary: min/max temp, representative icon.
    days = []
    by_date = {}
    for item in items or []:
        dt = item.get("dt", 0)
        dkey = _local_date(dt, tz_offset)
        if dkey is None:
            continue
        if dkey not in by_date:
            entry = {
                "date": dkey,
                "dt": dt,
                "min": None,
                "max": None,
                "pick_dt": dt,
                "pick_hour": 99,
                "weather": {},
            }
            by_date[dkey] = entry
            days.append(entry)
        entry = by_date[dkey]
        t = safe_get(item, "main", "temp", default=None)
        try:
            if t is not None:
                tv = float(t)
                if entry["min"] is None or tv < entry["min"]:
                    entry["min"] = tv
                if entry["max"] is None or tv > entry["max"]:
                    entry["max"] = tv
        except Exception:
            pass
        # pick weather closest to 12:00 local
        try:
            tm = time.localtime(int(dt) + int(tz_offset))
            hour = tm[3]
            score = abs(hour - 12)
        except Exception:
            score = 99
            hour = 99
        if score < entry["pick_hour"]:
            wlist = item.get("weather") or []
            w0 = wlist[0] if wlist else {}
            entry["weather"] = w0
            entry["pick_hour"] = score
            entry["pick_dt"] = dt
    # Skip today if there are later days (show "next days")
    try:
        today = _local_date(time.time(), tz_offset)
    except Exception:
        today = None
    if today is not None and len(days) > 1 and days[0]["date"] == today:
        days = days[1:]
    return days[:max_days]


def safe_get(dct, *keys, default=None):
    cur = dct
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


class WeatherApp:
    def __init__(self):
        self.key = load_api_key()
        self.location = load_location()
        self.current = None
        self.forecast = None
        self.error = ""
        self.last_update = None
        self.tz_offset = 0
        self._ntp_synced = False

    def _sync_time(self):
        # Reuse shared hw.sync_ntp() (same NTP approach as launcher/clock apps).
        if self._ntp_synced or not hw:
            return
        try:
            ok, _msg = hw.sync_ntp(host="pool.ntp.org", retries=2)
            if ok:
                self._ntp_synced = True
        except Exception:
            pass

    def _get_tz_offset(self):
        tz = self.tz_offset or 0
        if self.forecast:
            tz = safe_get(self.forecast, "city", "timezone", default=tz) or tz
        elif self.current:
            tz = self.current.get("timezone", tz) or tz
        self.tz_offset = tz
        return tz

    def _local_now(self):
        try:
            return time.localtime(int(time.time()) + int(self.tz_offset or 0))
        except Exception:
            return None

    def _time_str(self):
        tm = self._local_now()
        if not tm:
            return "--:--:--"
        return "%02d:%02d:%02d" % (tm[3], tm[4], tm[5])

    def _draw_clock(self, do_show=False):
        # Real-time NTP-synced clock in right upper corner of top card (beside temperature).
        x, y, w, h = 330, 38, 136, 34
        fb.fill_rect(x, y, w, h, DARK)
        fb.text("TIME", x + 48, y, GRAY)
        draw_big(x + 4, y + 12, self._time_str(), 2, GREEN, DARK)
        if do_show:
            d.show()

    def fetch(self):
        if not self.key:
            self.error = "Missing .openweathermap_key"
            return False
        if not hw or not hw.wifi_is_connected():
            self.error = "WiFi not connected"
            return False
        self.error = ""
        self._sync_time()
        try:
            cur, fc = fetch_weather(self.key, self.location)
            self.current = cur
            self.forecast = fc
            self._get_tz_offset()
            self.error = ""
            self.last_update = time.time()
            return True
        except Exception as e:
            msg = str(e)
            # Keep previous data visible if we already have it; store error for status line.
            self.error = msg[:120] if msg else "fetch error"
            return False

    def draw_loading(self, msg="Loading weather..."):
        fb.fill(BLACK)
        fb.rect(6, 6, 468, 468, CYAN)
        center_text("WEATHER", 18, CYAN, scale=2)
        center_text(msg[:32], 220, WHITE, scale=1)
        center_text("Please wait", 250, GRAY, scale=1)
        d.show()

    def draw(self):
        fb.fill(BLACK)
        fb.rect(4, 4, 472, 472, CYAN)
        fb.text("WEATHER", 10, 10, CYAN)
        if self.last_update:
            try:
                tm = time.localtime(int(self.last_update) + int(self.tz_offset or 0))
                fb.text("Updated %02d:%02d:%02d" % (tm[3], tm[4], tm[5]), 270, 10, GRAY)
            except Exception:
                pass
        if self.error and self.current:
            # subtle indicator: refresh failed but old data still shown
            fb.text("E", 462, 10, RED)

        # top card
        fb.fill_rect(10, 30, 460, 170, DARK)
        fb.rect(10, 30, 460, 170, BLUE)
        self._draw_clock()

        if self.error and not self.current:
            center_text("Weather error", 70, RED, scale=2)
            y = 120
            msg = self.error
            while msg and y < 180:
                fb.text(msg[:52], 20, y, WHITE)
                msg = msg[52:]
                y += 16
        elif self.current:
            name = str(self.current.get("name") or "Weather")
            country = safe_get(self.current, "sys", "country", default="") or ""
            title = name + ("," + country if country else "")
            fb.text(title[:30], 20, 40, WHITE)

            wlist = self.current.get("weather") or []
            w0 = wlist[0] if wlist else {}
            main = str(w0.get("main") or "")
            desc = str(w0.get("description") or main or "")
            wid = w0.get("id")
            kind = weather_kind(main, wid)
            draw_weather_icon(24, 62, kind, scale=2)

            temp = safe_get(self.current, "main", "temp", default=None)
            feels = safe_get(self.current, "main", "feels_like", default=None)
            hum = safe_get(self.current, "main", "humidity", default=None)
            wind = safe_get(self.current, "wind", "speed", default=None)

            draw_big(130, 70, fmt_temp(temp), 5, YELLOW, DARK)
            fb.text(desc[:24], 130, 120, WHITE)
            if feels is not None:
                fb.text("Feels like: %s" % fmt_temp(feels), 130, 140, GRAY)
            line2 = []
            if hum is not None:
                line2.append("Hum %s%%" % hum)
            if wind is not None:
                try:
                    line2.append("Wind %.1fm/s" % float(wind))
                except Exception:
                    line2.append("Wind %s" % wind)
            if line2:
                fb.text(("  ".join(line2))[:40], 130, 160, LIGHT_BLUE)
            # small symbol label
            fb.text(kind[:10], 30, 156, GRAY)
        else:
            center_text("No data", 100, GRAY, scale=2)

        # forecast section
        tz = self._get_tz_offset()
        items = []
        if self.forecast and isinstance(self.forecast.get("list"), list):
            items = self.forecast.get("list")

        # two columns: next hours (left) + next days (right)
        left_x = 10
        right_x = 250
        col_w = 220
        fb.text("Next hours", left_x + 4, 214, CYAN)
        fb.text("Next days", right_x + 4, 214, CYAN)
        fb.hline(10, 228, 460, GRAY)
        fb.vline(242, 210, 222, GRAY)

        # left: next hours
        y = 236
        hour_items = items[:6]
        if not hour_items and self.error:
            fb.text(self.error[:28], left_x + 4, y + 10, RED)
        elif not hour_items:
            fb.text("No forecast", left_x + 4, y + 10, GRAY)
        else:
            for item in hour_items:
                if y > 430:
                    break
                dt = item.get("dt", 0)
                hhmm = fmt_time_hhmm(dt, tz)
                t = safe_get(item, "main", "temp", default=None)
                wlist = item.get("weather") or []
                w0 = wlist[0] if wlist else {}
                main = str(w0.get("main") or "")
                desc = str(w0.get("description") or main)
                wid = w0.get("id")
                kind = weather_kind(main, wid)
                if ((y // 32) % 2 == 0):
                    fb.fill_rect(left_x, y - 2, 228, 30, 0x0841)
                fb.text(hhmm, left_x + 4, y + 6, YELLOW)
                draw_weather_icon(left_x + 48, y - 2, kind, scale=1)
                fb.text(fmt_temp(t), left_x + 92, y + 6, WHITE)
                fb.text(short_weather(desc, main)[:10], left_x + 132, y + 6, GRAY)
                y += 32

        # right: next days
        y = 236
        days = build_daily_forecast(items, tz, max_days=6)
        if not days and self.error:
            fb.text(self.error[:24], right_x + 4, y + 10, RED)
        elif not days:
            fb.text("No daily data", right_x + 4, y + 10, GRAY)
        else:
            for day in days:
                if y > 430:
                    break
                label = _weekday_short(day.get("pick_dt", 0), tz)
                w0 = day.get("weather") or {}
                main = str(w0.get("main") or "")
                wid = w0.get("id")
                kind = weather_kind(main, wid)
                tmin = day.get("min")
                tmax = day.get("max")
                if tmin is None and tmax is None:
                    trng = "?/?"
                else:
                    tmin_s = str(int(round(tmin))) if tmin is not None else "?"
                    tmax_s = str(int(round(tmax))) if tmax is not None else "?"
                    trng = "%s/%sC" % (tmin_s, tmax_s)
                desc = str(w0.get("description") or main)
                if ((y // 32) % 2 == 0):
                    fb.fill_rect(right_x, y - 2, 220, 30, 0x0841)
                fb.text(label, right_x + 4, y + 6, YELLOW)
                draw_weather_icon(right_x + 40, y - 2, kind, scale=1)
                fb.text(trng[:8], right_x + 84, y + 6, WHITE)
                fb.text(short_weather(desc, main)[:7], right_x + 150, y + 6, GRAY)
                y += 32

        # buttons / hint
        fb.fill_rect(10, 438, 110, 34, rgb(40, 60, 90))
        fb.rect(10, 438, 110, 34, WHITE)
        fb.text("REFRESH", 33, 450, WHITE)

        city = location_name(self.location)
        fb.fill_rect(130, 438, 220, 34, rgb(30, 70, 60))
        fb.rect(130, 438, 220, 34, WHITE)
        label = "CITY: " + city
        fb.text(label[:24], 140 + max(0, (200 - len(label[:24]) * 8) // 2), 450, WHITE)

        fb.fill_rect(360, 438, 110, 34, rgb(70, 35, 35))
        fb.rect(360, 438, 110, 34, WHITE)
        fb.text("EXIT", 398, 450, WHITE)
        d.show()

    def run(self):
        touch_init()
        refresh_ms = 5 * 60 * 1000
        self.draw_loading()
        self.fetch()
        self.draw()
        last_fetch_ms = time.ticks_ms()
        while True:
            remaining = refresh_ms - time.ticks_diff(time.ticks_ms(), last_fetch_ms)
            if remaining <= 0:
                # auto-refresh: keep UI quiet if we already have data
                if not self.current:
                    self.draw_loading("Refreshing...")
                self.fetch()
                self.draw()
                last_fetch_ms = time.ticks_ms()
                continue
            p = wait_tap(timeout_ms=1000)
            if p is None:
                # Update real-time clock every second (no full redraw).
                if not hw:
                    time.sleep_ms(1000)
                self._draw_clock(do_show=True)
                continue
            x, y = p
            # refresh
            if 10 <= x <= 120 and 438 <= y <= 472:
                self.draw_loading("Refreshing...")
                self.fetch()
                self.draw()
                last_fetch_ms = time.ticks_ms()
                # debounce
                time.sleep_ms(250)
            # city/location cycle
            elif 130 <= x <= 350 and 438 <= y <= 472:
                name, query = next_location(self.location)
                self.location = query
                save_location(self.location)
                self.current = None
                self.forecast = None
                self.error = ""
                self.draw_loading("Loading " + name + "...")
                self.fetch()
                self.draw()
                last_fetch_ms = time.ticks_ms()
                time.sleep_ms(250)
            # exit
            elif 360 <= x <= 470 and 438 <= y <= 472:
                try:
                    fb.fill(BLACK)
                    d.show()
                except Exception:
                    pass
                return
            # tap top area also refreshes
            elif y < 210:
                self.draw_loading("Refreshing...")
                self.fetch()
                self.draw()
                last_fetch_ms = time.ticks_ms()
                time.sleep_ms(250)


def main():
    app = WeatherApp()
    app.run()


try:
    main()
except Exception as e:
    try:
        fb.fill(BLACK)
        fb.text("Weather error:", 10, 10, RED)
        fb.text(str(type(e).__name__)[:52], 10, 30, YELLOW)
        msg = str(e)
        y = 50
        while msg and y < 460:
            fb.text(msg[:52], 10, y, WHITE)
            msg = msg[52:]
            y += 20
        fb.text("Touch to exit", 10, 460, GRAY)
        d.show()
        if hw:
            hw.touch_wait(timeout_ms=15000)
    except Exception:
        pass
