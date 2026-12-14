"""Hello World demo - shows a greeting"""
# color: #E65A78
import time

# When launched by launcher, d and fb are provided in globals.
try:
    d
    fb
except NameError:
    from esp32_4848s040 import DPI
    d = DPI()
    fb = d.fbuf

BLACK = 0x0000
WHITE = 0xFFFF
GREEN = 0x07E0
CYAN = 0x07FF

fb.fill(BLACK)
fb.rect(10, 10, 460, 460, CYAN)
fb.text("Hello from SD card!", 140, 120, WHITE)
fb.text("This app was loaded from /sd", 100, 160, GREEN)
fb.text("Returning to menu in 5s...", 112, 220, CYAN)
d.show()
time.sleep(5)
