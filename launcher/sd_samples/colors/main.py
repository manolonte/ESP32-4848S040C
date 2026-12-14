"""Color bars demo - shows RGB colors"""
# color: #28BEBE
import time

try:
    d
    fb
except NameError:
    from esp32_4848s040 import DPI
    d = DPI()
    fb = d.fbuf

colors = [
    (0xF800, "RED"),
    (0x07E0, "GREEN"),
    (0x001F, "BLUE"),
    (0xFFE0, "YELLOW"),
    (0x07FF, "CYAN"),
    (0xF81F, "MAGENTA"),
    (0xFFFF, "WHITE"),
]

fb.fill(0x0000)
fb.text("Color bars demo (/sd)", 130, 20, 0xFFFF)
y = 50
h = 50
for c, name in colors:
    fb.fill_rect(40, y, 400, h - 6, c)
    fb.text(name, 50, y + 16, 0x0000 if c != 0x001F else 0xFFFF)
    y += h

fb.text("Returning to menu in 5s...", 112, 430, 0xFFFF)
d.show()
time.sleep(5)
