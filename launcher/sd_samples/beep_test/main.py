"""Beep test - beep speaker every 1s until screen touch"""
# color: #F07846
# Simple beep test for Guition ESP32-4848S040C (NS4168 I2S speaker variant).
# Beeps every 1 second until the screen is touched.

import time

try:
    import hw
except Exception:
    hw = None

try:
    from machine import Pin, I2S
except Exception:
    Pin = None
    I2S = None

try:
    d  # noqa
    fb  # noqa
except NameError:
    from esp32_4848s040 import DPI  # type: ignore
    d = DPI()
    fb = d.fbuf

# --- config ------------------------------------------------------------------
I2S_ID = 0
I2S_BCLK = 1
I2S_WS = 2
I2S_DOUT = 40  # DATA / SDIN (per reference)

BEEP_FREQ = 1000
BEEP_MS = 150
PERIOD_MS = 1000
SAMPLE_RATE = 16000
AMP = 20000


def rgb(r, g, b):
    if hw:
        return hw.rgb(r, g, b)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

BLACK = rgb(0, 0, 0)
WHITE = rgb(255, 255, 255)
GREEN = rgb(0, 220, 90)
YELLOW = rgb(255, 220, 0)
RED = rgb(255, 90, 90)
GRAY = rgb(160, 160, 160)
CYAN = rgb(0, 220, 220)


def draw(status="", err=""):
    fb.fill(BLACK)
    fb.rect(8, 8, 464, 464, CYAN)
    fb.text("BEEP TEST (I2S)", 170, 30, WHITE)
    fb.text("BCLK=%d WS=%d DOUT=%d" % (I2S_BCLK, I2S_WS, I2S_DOUT), 120, 80, YELLOW)
    fb.text("Beeps every %d ms" % PERIOD_MS, 150, 110, GRAY)
    fb.text("Touch screen to stop/exit", 130, 160, GREEN)
    if status:
        fb.text(status[:52], 20, 280, GREEN)
    if err:
        fb.text(("ERR: " + str(err))[:52], 20, 320, RED)
    d.show()


def make_tone(rate=SAMPLE_RATE, freq=BEEP_FREQ, ms=BEEP_MS, amp=AMP):
    n = int(rate * ms / 1000)
    buf = bytearray(n * 2)
    period = max(2, rate // freq)
    half = period // 2
    for i in range(n):
        v = amp if (i % period) < half else -amp
        if v < 0:
            v += 65536
        buf[2 * i] = v & 0xFF
        buf[2 * i + 1] = (v >> 8) & 0xFF
    return buf


_TONE = None
_AUDIO = None


def audio_init():
    global _AUDIO
    if I2S is None or Pin is None:
        raise RuntimeError("I2S not available")
    if _AUDIO is not None:
        return _AUDIO
    _AUDIO = I2S(
        I2S_ID,
        sck=Pin(I2S_BCLK),
        ws=Pin(I2S_WS),
        sd=Pin(I2S_DOUT),
        mode=I2S.TX,
        bits=16,
        format=I2S.MONO,
        rate=SAMPLE_RATE,
        ibuf=2048,
    )
    return _AUDIO


def beep_once():
    global _TONE
    if _TONE is None:
        _TONE = make_tone()
    audio = audio_init()
    audio.write(_TONE)


def audio_deinit():
    global _AUDIO
    if _AUDIO is not None:
        try:
            _AUDIO.deinit()
        except Exception:
            pass
        _AUDIO = None


def touched():
    if hw is None:
        return False
    try:
        p = hw.touch_read()
        if p is not None:
            while hw.touch_read() is not None:
                time.sleep_ms(20)
            return True
    except Exception:
        pass
    return False


def main():
    try:
        if hw:
            hw.touch_init()
    except Exception:
        pass

    draw(status="Starting...", err="")
    last = time.ticks_ms() - PERIOD_MS
    count = 0
    last_err = ""

    try:
        while True:
            now = time.ticks_ms()
            if time.ticks_diff(now, last) >= PERIOD_MS:
                count += 1
                draw(status="Beep #%d" % count, err=last_err)
                try:
                    beep_once()
                    last_err = ""
                except Exception as e:
                    last_err = str(e)
                    draw(status="Beep #%d (failed)" % count, err=last_err)
                last = time.ticks_ms()

            if touched():
                draw(status="Stopped by touch. Exiting...", err=last_err)
                time.sleep_ms(400)
                break
            time.sleep_ms(30)
    finally:
        audio_deinit()

    try:
        fb.fill(BLACK)
        d.show()
    except Exception:
        pass


try:
    main()
except Exception as e:
    try:
        fb.fill(BLACK)
        fb.text("Beep test error:", 10, 10, RED)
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
            hw.touch_init()
            hw.touch_wait(timeout_ms=15000)
    except Exception:
        pass
