"""Resistor color codes - 4/5 band resistor calculator"""
# color: #D28C46
# Resistor color code calculator for Guition ESP32-4848S040C (480x480 ST7701)
# Tap a band to cycle its color. Shows resistor value.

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

BLACK = 0x0000
WHITE = 0xFFFF
GRAY = hw.rgb(150, 150, 150) if hw else 0x8410
DARK = hw.rgb(25, 25, 35) if hw else 0x1082
PANEL = hw.rgb(40, 40, 55) if hw else 0x294A
YELLOW = 0xFFE0
CYAN = 0x07FF
RED = 0xF800
GREEN = 0x07E0


def C(r, g, b):
    return hw.rgb(r, g, b) if hw else ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


# (name, value, rgb565)
DIGIT_COLORS = [
    ("Black", 0, C(20, 20, 20)),
    ("Brown", 1, C(139, 69, 19)),
    ("Red", 2, C(220, 30, 30)),
    ("Orange", 3, C(255, 140, 0)),
    ("Yellow", 4, C(255, 230, 0)),
    ("Green", 5, C(0, 160, 60)),
    ("Blue", 6, C(40, 80, 220)),
    ("Violet", 7, C(160, 60, 200)),
    ("Gray", 8, C(140, 140, 140)),
    ("White", 9, C(240, 240, 240)),
]

MULT_COLORS = [
    ("Black", 1, C(20, 20, 20)),
    ("Brown", 10, C(139, 69, 19)),
    ("Red", 100, C(220, 30, 30)),
    ("Orange", 1000, C(255, 140, 0)),
    ("Yellow", 10000, C(255, 230, 0)),
    ("Green", 100000, C(0, 160, 60)),
    ("Blue", 1000000, C(40, 80, 220)),
    ("Violet", 10000000, C(160, 60, 200)),
    ("Gray", 100000000, C(140, 140, 140)),
    ("White", 1000000000, C(240, 240, 240)),
    ("Gold", 0.1, C(212, 175, 55)),
    ("Silver", 0.01, C(192, 192, 192)),
]

TOL_COLORS = [
    ("Brown", "±1%", C(139, 69, 19)),
    ("Red", "±2%", C(220, 30, 30)),
    ("Green", "±0.5%", C(0, 160, 60)),
    ("Blue", "±0.25%", C(40, 80, 220)),
    ("Violet", "±0.1%", C(160, 60, 200)),
    ("Gray", "±0.05%", C(140, 140, 140)),
    ("Gold", "±5%", C(212, 175, 55)),
    ("Silver", "±10%", C(192, 192, 192)),
]


def fmt_ohms(value):
    try:
        v = float(value)
    except Exception:
        return str(value)
    if v >= 1_000_000_000:
        s = "%.2fG" % (v / 1_000_000_000)
    elif v >= 1_000_000:
        s = "%.2fM" % (v / 1_000_000)
    elif v >= 1_000:
        s = "%.2fk" % (v / 1_000)
    elif v >= 1:
        s = "%.2f" % v
    else:
        s = "%.2f" % v
    # trim trailing zeros
    if "." in s:
        while s.endswith("0"):
            s = s[:-1]
        if s.endswith("."):
            s = s[:-1]
    return s + " ohm"


class ResistorApp:
    def __init__(self):
        self.mode = 4  # 4 or 5 bands
        # indices into color lists
        self.d1 = 1  # Brown
        self.d2 = 0  # Black
        self.d3 = 0  # Black (5-band only)
        self.mul = 2 # Red (x100)
        self.tol = 6 # Gold

    def bands(self):
        if self.mode == 4:
            return [
                ("Digit 1", DIGIT_COLORS, self.d1),
                ("Digit 2", DIGIT_COLORS, self.d2),
                ("Multiplier", MULT_COLORS, self.mul),
                ("Tolerance", TOL_COLORS, self.tol),
            ]
        return [
            ("Digit 1", DIGIT_COLORS, self.d1),
            ("Digit 2", DIGIT_COLORS, self.d2),
            ("Digit 3", DIGIT_COLORS, self.d3),
            ("Multiplier", MULT_COLORS, self.mul),
            ("Tolerance", TOL_COLORS, self.tol),
        ]

    def band_value(self, idx):
        b = self.bands()[idx]
        return b[1][b[2]]

    def cycle_band(self, idx, direction=1):
        bname, colors, _cur = self.bands()[idx]
        if self.mode == 4:
            keys = ["d1", "d2", "mul", "tol"]
        else:
            keys = ["d1", "d2", "d3", "mul", "tol"]
        key = keys[idx]
        cur = getattr(self, key)
        setattr(self, key, (cur + direction) % len(colors))

    def calc_value(self):
        if self.mode == 4:
            digits = DIGIT_COLORS[self.d1][1] * 10 + DIGIT_COLORS[self.d2][1]
        else:
            digits = DIGIT_COLORS[self.d1][1] * 100 + DIGIT_COLORS[self.d2][1] * 10 + DIGIT_COLORS[self.d3][1]
        mult = MULT_COLORS[self.mul][1]
        tol = TOL_COLORS[self.tol][1]
        return digits * mult, tol

    def draw_resistor(self):
        # resistor body
        bx, by, bw, bh = 40, 110, 400, 90
        body = C(225, 200, 150)
        wire = C(180, 180, 180)
        fb.fill_rect(10, by + bh // 2 - 4, 30, 8, wire)
        fb.fill_rect(bx + bw, by + bh // 2 - 4, 30, 8, wire)
        fb.fill_rect(bx, by, bw, bh, body)
        fb.rect(bx, by, bw, bh, C(120, 100, 70))
        # rounded-ish ends
        fb.fill_rect(bx - 10, by + 10, 15, bh - 20, body)
        fb.fill_rect(bx + bw - 5, by + 10, 15, bh - 20, body)

        bands = self.bands()
        n = len(bands)
        # place bands across resistor
        left = bx + 45
        right = bx + bw - 45
        if n > 1:
            step = (right - left) // (n - 1)
        else:
            step = 0
        self.band_rects = []
        for i, (_name, colors, idx) in enumerate(bands):
            x = left + i * step - 10
            # last band (tolerance) a bit separated visually for 4/5 band
            if i == n - 1:
                x = right - 10
            y = by + 4
            w = 20
            h = bh - 8
            color = colors[idx][2]
            fb.fill_rect(x, y, w, h, color)
            fb.rect(x, y, w, h, BLACK)
            self.band_rects.append((x - 8, by - 10, w + 16, bh + 20))

    def draw(self):
        fb.fill(BLACK)
        fb.text("RESISTOR COLOR CODES", 120, 8, WHITE)
        mode_txt = "%d-BAND RESISTOR" % self.mode
        fb.text(mode_txt, 150, 28, CYAN)
        fb.text("Tap a band to change color", 120, 48, GRAY)

        self.draw_resistor()

        # band labels and values
        bands = self.bands()
        y = 230
        fb.hline(10, 220, 460, GRAY)
        for i, (name, colors, idx) in enumerate(bands):
            cname, cval, ccolor = colors[idx]
            row_y = y + i * 34
            # color swatch
            fb.fill_rect(20, row_y, 24, 24, ccolor)
            fb.rect(20, row_y, 24, 24, WHITE)
            fb.text(name[:11], 54, row_y + 8, GRAY)
            fb.text(cname[:10], 170, row_y + 8, WHITE)
            # show value meaning
            if name.startswith("Digit"):
                meaning = str(cval)
            elif name == "Multiplier":
                meaning = "x" + fmt_ohms(cval).replace(" ohm", "")
            else:
                meaning = str(cval)
            fb.text(meaning[:10], 290, row_y + 8, YELLOW)

        # result
        value, tol = self.calc_value()
        fb.fill_rect(20, 410, 280, 56, DARK)
        fb.rect(20, 410, 280, 56, GREEN)
        fb.text("VALUE:", 30, 418, GRAY)
        val_txt = fmt_ohms(value) + " " + str(tol)
        # big-ish text
        if hw:
            hw.draw_big_text(fb, 30, 436, val_txt[:18], 2, GREEN, DARK)
        else:
            fb.text(val_txt[:24], 30, 438, GREEN)

        # buttons
        other = 5 if self.mode == 4 else 4
        # mode button
        fb.fill_rect(320, 410, 150, 26, C(40, 70, 120))
        fb.rect(320, 410, 150, 26, WHITE)
        fb.text("%d-BAND" % other, 365, 419, WHITE)
        # exit
        fb.fill_rect(320, 442, 150, 26, C(90, 40, 40))
        fb.rect(320, 442, 150, 26, WHITE)
        fb.text("EXIT", 380, 451, WHITE)

        d.show()

    def handle_touch(self, x, y):
        # band taps
        for i, (bx, by, bw, bh) in enumerate(getattr(self, "band_rects", [])):
            if bx <= x <= bx + bw and by <= y <= by + bh:
                self.cycle_band(i, 1)
                self.draw()
                return True

        # mode button
        if 320 <= x <= 470 and 410 <= y <= 436:
            self.mode = 5 if self.mode == 4 else 4
            self.draw()
            return True

        # exit
        if 320 <= x <= 470 and 442 <= y <= 468:
            return False

        # also allow tapping rows to cycle that band
        bands = self.bands()
        y0 = 230
        for i in range(len(bands)):
            row_y = y0 + i * 34
            if 20 <= x <= 470 and row_y <= y <= row_y + 28:
                self.cycle_band(i, 1)
                self.draw()
                return True

        return True

    def run(self):
        if hw:
            try:
                hw.touch_init()
            except Exception:
                pass
        self.draw()
        while True:
            p = hw.touch_wait(timeout_ms=30000) if hw else None
            if p is None:
                continue
            x, y = p
            if not self.handle_touch(x, y):
                try:
                    fb.fill(BLACK)
                    d.show()
                except Exception:
                    pass
                return


try:
    ResistorApp().run()
except Exception as e:
    try:
        fb.fill(BLACK)
        fb.text("Resistor app error:", 10, 10, RED)
        msg = str(e)
        y = 40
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
