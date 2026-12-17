"""Scales - major/minor scale notes and alto sax transposition"""
# color: #78B446
# Scale notes app for Guition ESP32-4848S040C (480x480 ST7701)
# Choose root and major/minor. Shows scale notes and Alto Sax (Eb) concert key.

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
DARK = hw.rgb(25, 28, 40) if hw else 0x10A4
PANEL = hw.rgb(35, 40, 55) if hw else 0x2146
CYAN = 0x07FF
YELLOW = 0xFFE0
GREEN = 0x07E0
ORANGE = hw.rgb(255, 160, 60) if hw else 0xFD20


def C(r, g, b):
    return hw.rgb(r, g, b) if hw else ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


# Use sharps; show some common enharmonic names for display convenience
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Preferred display names for common flat keys
PREFERRED = {
    "Db": ["Db", "Eb", "F", "Gb", "Ab", "Bb", "C"],
    "Eb": ["Eb", "F", "G", "Ab", "Bb", "C", "D"],
    "Gb": ["Gb", "Ab", "Bb", "Cb", "Db", "Eb", "F"],
    "Ab": ["Ab", "Bb", "C", "Db", "Eb", "F", "G"],
    "Bb": ["Bb", "C", "D", "Eb", "F", "G", "A"],
}

# Root options shown to user (includes common enharmonics)
ROOTS = [
    ("C", 0), ("C#/Db", 1), ("D", 2), ("Eb", 3), ("E", 4), ("F", 5),
    ("F#/Gb", 6), ("G", 7), ("Ab", 8), ("A", 9), ("Bb", 10), ("B", 11),
]

MAJOR_INTERVALS = [0, 2, 4, 5, 7, 9, 11]
MINOR_INTERVALS = [0, 2, 3, 5, 7, 8, 10]
BLUES_INTERVALS = [0, 3, 5, 6, 7, 10]  # minor blues scale


def note_name(idx):
    return NOTE_NAMES[idx % 12]


def scale_notes(root_idx, mode):
    intervals = MAJOR_INTERVALS if mode == "major" else MINOR_INTERVALS
    return [note_name(root_idx + i) for i in intervals]


def pretty_root(root_label):
    # for display in sentence
    return root_label


def root_simple_name(root_label):
    # pick first name
    return root_label.split("/")[0]


def concert_for_alto_written(root_idx):
    # Alto sax is Eb: written pitch sounds a major 6th lower (= +3 semitones in note name)
    # Example: written C -> concert Eb
    return (root_idx + 3) % 12


def note_label_for_index(idx, prefer_flat=False):
    names_sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    names_flat =  ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
    return names_flat[idx % 12] if prefer_flat else names_sharp[idx % 12]


def format_scale_notes(root_idx, mode, root_label):
    # choose flat/sharp spelling for readability
    prefer_flat = root_label in ("F", "Bb", "Eb", "Ab", "C#/Db")
    if root_label == "F#/Gb":
        prefer_flat = False  # use F# spelling by default
    names_sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    names_flat =  ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
    names = names_flat if prefer_flat else names_sharp
    if mode == "major":
        intervals = MAJOR_INTERVALS
    elif mode == "minor":
        intervals = MINOR_INTERVALS
    else:
        intervals = BLUES_INTERVALS
    out = [names[(root_idx + i) % 12] for i in intervals]

    # Fix common enharmonics for nicer theory display
    if mode == "major":
        if root_label == "F#/Gb":
            out = ["F#", "G#", "A#", "B", "C#", "D#", "E#"]
        if root_label == "C#/Db":
            out = ["Db", "Eb", "F", "Gb", "Ab", "Bb", "C"]
        if root_label == "B":
            out = ["B", "C#", "D#", "E", "F#", "G#", "A#"]
    elif mode == "minor":
        if root_label == "F#/Gb":
            out = ["F#", "G#", "A", "B", "C#", "D", "E"]
        if root_label == "C#/Db":
            out = ["C#", "D#", "E", "F#", "G#", "A", "B"]
        if root_label == "Ab":
            out = ["Ab", "Bb", "Cb", "Db", "Eb", "Fb", "Gb"]
        if root_label == "Eb":
            out = ["Eb", "F", "Gb", "Ab", "Bb", "Cb", "Db"]
        if root_label == "Bb":
            out = ["Bb", "C", "Db", "Eb", "F", "Gb", "Ab"]
    else:
        # Blues: prefer common spellings
        if root_label == "F#/Gb":
            out = ["F#", "A", "B", "C", "C#", "E"]
        if root_label == "C#/Db":
            out = ["Db", "E", "Gb", "G", "Ab", "B"]
    return out


class ScalesApp:
    def __init__(self):
        self.root_idx = 0  # C
        self.mode = "major"  # major/minor

    def current_root_label(self):
        return ROOTS[self.root_idx][1 - 1]  # (label, idx)

    def current_root(self):
        return ROOTS[self.root_idx]

    def root_note_index(self):
        return self.current_root()[1]

    def root_note_label(self):
        return self.current_root()[0]

    def mode_label(self):
        if self.mode == "major":
            return "Major"
        if self.mode == "minor":
            return "Minor"
        return "Blues"

    def draw_button(self, x, y, w, h, label, bg, fg=WHITE, border=WHITE):
        fb.fill_rect(x, y, w, h, bg)
        fb.rect(x, y, w, h, border)
        tx = x + max(0, (w - len(label) * 8) // 2)
        ty = y + max(0, (h - 8) // 2)
        fb.text(label, tx, ty, fg)

    def draw(self):
        fb.fill(DARK)
        fb.rect(4, 4, 472, 472, CYAN)
        fb.text("SCALE NOTES", 185, 12, WHITE)

        # root selector
        fb.fill_rect(14, 40, 452, 86, PANEL)
        fb.rect(14, 40, 452, 86, GRAY)
        fb.text("Tonality (root):", 24, 48, GRAY)
        self.draw_button(24, 72, 56, 44, "<", C(50, 70, 120))
        self.draw_button(400, 72, 56, 44, ">", C(50, 70, 120))
        root = self.root_note_label()
        if hw:
            hw.draw_big_text(fb, 150, 74, root, 3, YELLOW, PANEL)
        else:
            fb.text(root, 210, 86, YELLOW)

        # mode selector
        fb.text("Mode:", 24, 140, GRAY)
        major_bg = C(40, 120, 70) if self.mode == "major" else C(50, 50, 60)
        minor_bg = C(40, 120, 70) if self.mode == "minor" else C(50, 50, 60)
        blues_bg = C(40, 120, 70) if self.mode == "blues" else C(50, 50, 60)
        self.draw_button(90, 132, 110, 40, "MAJOR", major_bg)
        self.draw_button(210, 132, 110, 40, "MINOR", minor_bg)
        self.draw_button(330, 132, 110, 40, "BLUES", blues_bg)

        # scale notes
        fb.fill_rect(14, 188, 452, 120, PANEL)
        fb.rect(14, 188, 452, 120, GREEN)
        title = root_simple_name(root) + " " + self.mode_label() + " scale"
        fb.text(title[:40], 24, 198, GREEN)

        notes = format_scale_notes(self.root_note_index(), self.mode, self.root_note_label())
        # draw notes as boxes
        x0 = 24
        y0 = 228
        bw = 58
        bh = 56
        gap = 4
        for i, n in enumerate(notes):
            x = x0 + i * (bw + gap)
            bg = C(60, 90, 60) if i == 0 else C(45, 50, 70)
            fb.fill_rect(x, y0, bw, bh, bg)
            fb.rect(x, y0, bw, bh, WHITE)
            # note name
            tx = x + max(0, (bw - len(n) * 8) // 2)
            fb.text(n, tx, y0 + 14, WHITE)
            # degree
            deg = str(i + 1)
            fb.text(deg, x + max(0, (bw - len(deg) * 8) // 2), y0 + 36, GRAY)

        # Alto sax transposition
        fb.fill_rect(14, 322, 452, 92, PANEL)
        fb.rect(14, 322, 452, 92, ORANGE)
        fb.text("Alto Sax (Eb) transposition", 24, 332, ORANGE)
        written_root_idx = self.root_note_index()
        concert_idx = concert_for_alto_written(written_root_idx)
        # prefer flats for concert display sometimes
        concert_name = note_label_for_index(concert_idx, prefer_flat=True)
        # also show sharp name if different/useful
        concert_sharp = note_label_for_index(concert_idx, prefer_flat=False)
        concert_label = concert_name if concert_name == concert_sharp else (concert_name + "/" + concert_sharp)
        written = root_simple_name(root) + " " + self.mode_label()
        concert = concert_label + " " + self.mode_label()
        fb.text("Alto sax written: " + written, 24, 354, WHITE)
        fb.text("Piano/Concert: " + concert, 24, 374, YELLOW)
        fb.text("(Eb sax: written C sounds as concert Eb)", 24, 394, GRAY)

        # exit
        self.draw_button(165, 426, 150, 44, "EXIT", C(90, 40, 40))
        d.show()

    def handle_touch(self, x, y):
        # root prev/next
        if 24 <= x <= 80 and 72 <= y <= 116:
            self.root_idx = (self.root_idx - 1) % len(ROOTS)
            self.draw()
            return True
        if 400 <= x <= 456 and 72 <= y <= 116:
            self.root_idx = (self.root_idx + 1) % len(ROOTS)
            self.draw()
            return True

        # mode
        if 90 <= x <= 200 and 132 <= y <= 172:
            self.mode = "major"
            self.draw()
            return True
        if 210 <= x <= 320 and 132 <= y <= 172:
            self.mode = "minor"
            self.draw()
            return True
        if 330 <= x <= 440 and 132 <= y <= 172:
            self.mode = "blues"
            self.draw()
            return True

        # exit
        if 165 <= x <= 315 and 426 <= y <= 470:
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
    ScalesApp().run()
except Exception as e:
    try:
        fb.fill(BLACK)
        fb.text("Scales app error:", 10, 10, 0xF800)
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
