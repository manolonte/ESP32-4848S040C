"""Electromagnetic spectrum - spectrum regions and descriptions"""
# color: #5AA0E6
# Electromagnetic spectrum app for Guition ESP32-4848S040C (480x480 ST7701)
# Left/Right to browse regions. Touch EXIT to return to launcher.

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
DARK = hw.rgb(20, 24, 36) if hw else 0x10A4
PANEL = hw.rgb(30, 34, 50) if hw else 0x18E6
CYAN = 0x07FF
YELLOW = 0xFFE0


def C(r, g, b):
    return hw.rgb(r, g, b) if hw else ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


REGIONS = [
    {
        "name": "Radio waves",
        "range": "Wavelength: > 1 m",
        "freq": "Frequency: < 300 MHz",
        "color": C(180, 40, 40),
        "desc": [
            "Longest wavelength, lowest energy.",
            "Used for radio, TV, AM/FM,",
            "cell communications and radar.",
            "Can travel long distances and",
            "pass through buildings.",
        ],
    },
    {
        "name": "Microwaves",
        "range": "Wavelength: 1 mm - 1 m",
        "freq": "Frequency: 300 MHz - 300 GHz",
        "color": C(220, 90, 40),
        "desc": [
            "Used in microwave ovens, Wi-Fi,",
            "Bluetooth, GPS and satellite links.",
            "Also used in weather radar.",
            "Absorbed by water molecules,",
            "which heats food.",
        ],
    },
    {
        "name": "Infrared",
        "range": "Wavelength: 700 nm - 1 mm",
        "freq": "Frequency: 300 GHz - 430 THz",
        "color": C(220, 40, 120),
        "desc": [
            "Felt as heat. Emitted by warm",
            "objects (including people).",
            "Used in remote controls, thermal",
            "cameras and night vision.",
            "Just beyond red visible light.",
        ],
    },
    {
        "name": "Visible light",
        "range": "Wavelength: 400 - 700 nm",
        "freq": "Frequency: 430 - 750 THz",
        "color": C(60, 200, 80),
        "desc": [
            "The only part humans can see.",
            "Colors: red, orange, yellow,",
            "green, blue, indigo, violet.",
            "Sunlight contains all visible",
            "colors mixed together (white).",
        ],
    },
    {
        "name": "Ultraviolet",
        "range": "Wavelength: 10 - 400 nm",
        "freq": "Frequency: 750 THz - 30 PHz",
        "color": C(140, 70, 220),
        "desc": [
            "Higher energy than visible light.",
            "Causes sunburn and can damage DNA.",
            "Used for sterilization, black",
            "lights and astronomy.",
            "Mostly absorbed by ozone layer.",
        ],
    },
    {
        "name": "X-rays",
        "range": "Wavelength: 0.01 - 10 nm",
        "freq": "Frequency: 30 PHz - 30 EHz",
        "color": C(70, 140, 230),
        "desc": [
            "High-energy radiation that can",
            "pass through soft tissue.",
            "Used in medical imaging and",
            "airport security scanners.",
            "Too much exposure is harmful.",
        ],
    },
    {
        "name": "Gamma rays",
        "range": "Wavelength: < 0.01 nm",
        "freq": "Frequency: > 30 EHz",
        "color": C(120, 220, 255),
        "desc": [
            "Shortest wavelength, highest energy.",
            "Produced by radioactive decay,",
            "nuclear reactions and cosmic events.",
            "Used in cancer treatment and",
            "sterilizing medical equipment.",
        ],
    },
]


class SpectrumApp:
    def __init__(self):
        self.index = 0
        # visible window for top bar (how many region boxes shown)
        self.window = 4

    def bar_layout(self):
        x0 = 10
        y0 = 52
        total_w = 460
        h = 54
        n = len(REGIONS)
        box_w = total_w // n
        return x0, y0, total_w, h, box_w, n

    def draw_spectrum_bar(self):
        # Full bar with all regions, selected highlighted
        x0, y0, total_w, h, box_w, n = self.bar_layout()
        # draw boxes
        for i, reg in enumerate(REGIONS):
            bx = x0 + i * box_w
            bw = box_w if i < n - 1 else (x0 + total_w - bx)
            color = reg["color"]
            fb.fill_rect(bx, y0, bw, h, color)
            fb.rect(bx, y0, bw, h, BLACK)
            # short label (vertical space tight; use small abbrev)
            label = reg["name"].split()[0][:5]
            # center label
            tx = bx + max(0, (bw - len(label) * 8) // 2)
            # choose text color for contrast
            txt_col = BLACK if i in (3, 6) else WHITE
            fb.text(label, tx, y0 + 22, txt_col)

        # highlight selected
        i = self.index
        bx = x0 + i * box_w
        bw = box_w if i < n - 1 else (x0 + total_w - bx)
        fb.rect(bx, y0, bw, h, WHITE)
        fb.rect(bx + 1, y0 + 1, bw - 2, h - 2, WHITE)
        # arrow/marker below selected
        mx = bx + bw // 2
        for dy in range(0, 8):
            w = 8 - dy
            fb.hline(mx - w, y0 + h + 2 + dy, w * 2 + 1, WHITE)

    def region_at(self, x, y):
        x0, y0, total_w, h, box_w, n = self.bar_layout()
        if not (x0 <= x < x0 + total_w and y0 <= y <= y0 + h + 12):
            return None
        i = (x - x0) // box_w
        if i < 0:
            i = 0
        if i >= n:
            i = n - 1
        return i

    def draw_visible_band(self, x, y, w, h):
        # rainbow strip for visible light
        colors = [
            C(180, 0, 0), C(255, 80, 0), C(255, 220, 0),
            C(0, 200, 0), C(0, 120, 255), C(80, 0, 180), C(160, 0, 220)
        ]
        n = len(colors)
        sw = w // n
        for i, col in enumerate(colors):
            bx = x + i * sw
            bw = sw if i < n - 1 else (x + w - bx)
            fb.fill_rect(bx, y, bw, h, col)

    def draw(self):
        reg = REGIONS[self.index]
        fb.fill(DARK)
        fb.rect(4, 4, 472, 472, CYAN)
        fb.text("ELECTROMAGNETIC SPECTRUM", 90, 14, WHITE)
        fb.text("%d/%d" % (self.index + 1, len(REGIONS)), 430, 14, GRAY)

        # top spectrum bar
        self.draw_spectrum_bar()

        # info panel
        px, py, pw, ph = 10, 126, 460, 250
        fb.fill_rect(px, py, pw, ph, PANEL)
        fb.rect(px, py, pw, ph, reg["color"])

        # region name
        name = reg["name"]
        fb.fill_rect(px + 1, py + 1, pw - 2, 34, reg["color"])
        txt_col = BLACK if self.index in (3, 6) else WHITE
        tx = px + max(0, (pw - len(name) * 8) // 2)
        fb.text(name, tx, py + 10, txt_col)

        # range/frequency
        fb.text(reg["range"], px + 14, py + 48, YELLOW)
        fb.text(reg["freq"], px + 14, py + 68, CYAN)

        # description
        y = py + 100
        for line in reg["desc"]:
            fb.text(line[:52], px + 14, y, WHITE)
            y += 22

        # visible light special rainbow
        if reg["name"] == "Visible light":
            fb.text("Visible colors:", px + 14, py + 214, GRAY)
            self.draw_visible_band(px + 150, py + 210, 280, 18)
            # labels
            fb.text("R", px + 156, py + 232, C(255, 100, 100))
            fb.text("O", px + 196, py + 232, C(255, 160, 60))
            fb.text("Y", px + 236, py + 232, YELLOW)
            fb.text("G", px + 276, py + 232, C(80, 255, 80))
            fb.text("B", px + 316, py + 232, C(100, 160, 255))
            fb.text("V", px + 390, py + 232, C(200, 120, 255))

        # nav hint
        fb.text("Tap a region label above for details", 90, 400, GRAY)

        # exit button
        fb.fill_rect(165, 424, 150, 46, C(90, 40, 40))
        fb.rect(165, 424, 150, 46, WHITE)
        fb.text("EXIT", 223, 440, WHITE)

        d.show()

    def handle_touch(self, x, y):
        # top spectrum labels select region
        idx = self.region_at(x, y)
        if idx is not None:
            self.index = idx
            self.draw()
            return True

        # exit button
        if 165 <= x <= 315 and 424 <= y <= 470:
            return False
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
    SpectrumApp().run()
except Exception as e:
    try:
        fb.fill(BLACK)
        fb.text("Spectrum app error:", 10, 10, 0xF800)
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
