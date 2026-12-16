"""Egg timer - kitchen timer with presets and alarm"""
# color: #F0AA28
# Egg timer / kitchen timer for Guition ESP32-4848S040C
# Integrated with launcher (uses d/fb/hw globals when available).

import time
import os
import struct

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


def rgb(r, g, b):
    if hw:
        return hw.rgb(r, g, b)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

BLACK = rgb(0, 0, 0)
WHITE = rgb(255, 255, 255)
GREEN = rgb(0, 220, 90)
CYAN = rgb(0, 220, 220)
YELLOW = rgb(255, 220, 0)
GRAY = rgb(160, 160, 160)
DARK = rgb(25, 28, 36)
PANEL = rgb(18, 22, 30)
BTN = rgb(45, 55, 75)
BTN_BORDER = rgb(100, 120, 150)
RED = rgb(255, 90, 90)
ORANGE = rgb(255, 180, 60)


def draw_big(x, y, text, scale, color, bg=BLACK):
    if hw:
        hw.draw_big_text(fb, x, y, text, scale, color, bg)
    else:
        fb.text(text, x, y, color)


class Button:
    def __init__(self, x, y, w, h, label, action, bg=BTN, fg=WHITE):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label = label
        self.action = action
        self.bg = bg
        self.fg = fg

    def contains(self, px, py):
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def draw(self):
        fb.fill_rect(self.x, self.y, self.w, self.h, self.bg)
        fb.rect(self.x, self.y, self.w, self.h, BTN_BORDER)
        tx = self.x + max(2, (self.w - len(self.label) * 8) // 2)
        ty = self.y + max(2, (self.h - 8) // 2)
        fb.text(self.label, tx, ty, self.fg)


class AlarmPlayer:
    """Play alarm WAV via I2S NS4168 (fallback to generated tone)."""

    def __init__(self, wav_path="/sd/alarm.wav"):
        self.wav_path = wav_path
        self.i2s = None
        self.rate = 16000
        self.bclk = 1
        self.ws = 2
        self.dout = 40

    def _init(self, rate=None):
        if I2S is None or Pin is None:
            return None
        rate = rate or self.rate
        if self.i2s is not None and rate == self.rate:
            return self.i2s
        self.deinit()
        self.rate = rate
        self.i2s = I2S(
            0,
            sck=Pin(self.bclk),
            ws=Pin(self.ws),
            sd=Pin(self.dout),
            mode=I2S.TX,
            bits=16,
            format=I2S.MONO,
            rate=self.rate,
            ibuf=4096,
        )
        return self.i2s

    def _tone(self, freq, ms, amp=12000):
        n = int(self.rate * ms / 1000)
        buf = bytearray(n * 2)
        period = max(2, self.rate // max(1, freq))
        half = period // 2
        for i in range(n):
            env = 1.0
            if i < 80:
                env = i / 80
            elif i > n - 80:
                env = max(0, (n - i) / 80)
            v = int((amp if (i % period) < half else -amp) * env)
            if v < 0:
                v += 65536
            buf[2 * i] = v & 0xFF
            buf[2 * i + 1] = (v >> 8) & 0xFF
        return buf

    def _play_wav_once(self, should_stop=None):
        # Minimal WAV parser (no 'wave' module needed)
        try:
            with open(self.wav_path, "rb") as f:
                hdr = f.read(44)
                if len(hdr) < 44 or hdr[0:4] != b"RIFF" or hdr[8:12] != b"WAVE":
                    return False
                # find fmt/data chunks simply (assume standard 44-byte header)
                fmt_size = struct.unpack("<I", hdr[16:20])[0]
                audio_fmt = struct.unpack("<H", hdr[20:22])[0]
                nch = struct.unpack("<H", hdr[22:24])[0]
                rate = struct.unpack("<I", hdr[24:28])[0]
                bits = struct.unpack("<H", hdr[34:36])[0]
                # handle non-44 fmt sizes
                data_off = 12
                f.seek(12)
                data_size = 0
                while True:
                    ch = f.read(8)
                    if len(ch) < 8:
                        return False
                    cid = ch[0:4]
                    csz = struct.unpack("<I", ch[4:8])[0]
                    if cid == b"fmt ":
                        fmt = f.read(csz)
                        if len(fmt) < 16:
                            return False
                        audio_fmt = struct.unpack("<H", fmt[0:2])[0]
                        nch = struct.unpack("<H", fmt[2:4])[0]
                        rate = struct.unpack("<I", fmt[4:8])[0]
                        bits = struct.unpack("<H", fmt[14:16])[0]
                    elif cid == b"data":
                        data_size = csz
                        break
                    else:
                        f.seek(csz, 1)
                if audio_fmt != 1 or bits != 16 or nch not in (1, 2):
                    return False
                # init audio
                self.deinit()
                self.rate = rate
                fmt_i2s = I2S.MONO if nch == 1 else I2S.STEREO
                self.i2s = I2S(0, sck=Pin(self.bclk), ws=Pin(self.ws), sd=Pin(self.dout),
                               mode=I2S.TX, bits=16, format=fmt_i2s, rate=rate, ibuf=4096)
                audio = self.i2s
                if audio is None:
                    return False
                remaining = data_size
                while remaining > 0:
                    if should_stop and should_stop():
                        return True
                    n = 1024 if remaining > 1024 else remaining
                    data = f.read(n)
                    if not data:
                        break
                    remaining -= len(data)
                    try:
                        audio.write(data)
                    except Exception:
                        audio.write(memoryview(data))
            return True
        except Exception:
            return False

    def _play_generated(self, should_stop=None):
        audio = self._init(16000)
        if audio is None:
            for _ in range(6):
                if should_stop and should_stop():
                    return
                time.sleep_ms(250)
            return
        melody = [
            (523, 180), (0, 40), (659, 180), (0, 40), (784, 260), (0, 80),
            (659, 180), (0, 40), (784, 420), (0, 120),
        ]
        for _ in range(2):
            for freq, ms in melody:
                if should_stop and should_stop():
                    return
                if freq == 0:
                    time.sleep_ms(ms)
                else:
                    buf = self._tone(freq, ms)
                    try:
                        audio.write(buf)
                    except Exception:
                        return

    def play_end_sound(self, should_stop=None):
        """Play alarm.wav if present, else generated melody."""
        for _ in range(2):
            if should_stop and should_stop():
                return
            ok = self._play_wav_once(should_stop=should_stop)
            if not ok:
                self._play_generated(should_stop=should_stop)

    def play_preview(self, should_stop=None):
        """Play one pass of the selected alarm as a preview/sample."""
        if should_stop and should_stop():
            return
        ok = self._play_wav_once(should_stop=should_stop)
        if not ok:
            self._play_generated(should_stop=should_stop)

    def deinit(self):
        if self.i2s is not None:
            try:
                self.i2s.deinit()
            except Exception:
                pass
            self.i2s = None


def draw_7seg_digit(fb, x, y, w, h, t, ch, color, bg=BLACK):
    """Draw a 7-segment digit/colon. t=segment thickness."""
    # segments: a top, b upper-right, c lower-right, d bottom, e lower-left, f upper-left, g middle
    segs = {
        '0': 'abcdef',
        '1': 'bc',
        '2': 'abged',
        '3': 'abgcd',
        '4': 'fgbc',
        '5': 'afgcd',
        '6': 'afedcg',
        '7': 'abc',
        '8': 'abcdefg',
        '9': 'abcdfg',
        ' ': '',
        '-': 'g',
    }
    on = set(segs.get(ch, ''))
    # background
    fb.fill_rect(x, y, w, h, bg)
    def hseg(x1,y1,len_):
        fb.fill_rect(x1, y1, len_, t, color)
    def vseg(x1,y1,len_):
        fb.fill_rect(x1, y1, t, len_, color)
    # geometry
    pad = max(2, t//2)
    iw = w - 2*pad
    ih = h - 2*pad
    top = y + pad
    left = x + pad
    mid = y + h//2 - t//2
    bot = y + h - pad - t
    if 'a' in on: hseg(left+t, top, iw-2*t)
    if 'b' in on: vseg(left+iw-t, top+t, (ih//2)-t)
    if 'c' in on: vseg(left+iw-t, mid+t, (ih//2)-t)
    if 'd' in on: hseg(left+t, bot, iw-2*t)
    if 'e' in on: vseg(left, mid+t, (ih//2)-t)
    if 'f' in on: vseg(left, top+t, (ih//2)-t)
    if 'g' in on: hseg(left+t, mid, iw-2*t)


def draw_clock_text(fb, x, y, text, digit_w, digit_h, thickness, color, bg=BLACK, gap=8):
    cx = x
    for ch in text:
        if ch == ':':
            # colon
            fb.fill_rect(cx, y, thickness*2 + 4, digit_h, bg)
            dot = max(3, thickness)
            fx = cx + 2
            fb.fill_rect(fx, y + digit_h//3, dot, dot, color)
            fb.fill_rect(fx, y + (2*digit_h)//3 - dot, dot, dot, color)
            cx += thickness*2 + 4 + gap
        else:
            draw_7seg_digit(fb, cx, y, digit_w, digit_h, thickness, ch, color, bg)
            cx += digit_w + gap
    return cx - x


class EggTimerApp:
    PRESETS_MIN = [1.5, 2, 3, 4.5, 10, 15, 20, 30, 60]
    CONFIG_PATH = 'eggtimer.cfg'

    def __init__(self):
        self.total_ms = 3 * 60 * 1000
        self.remaining_ms = self.total_ms
        self.running = False
        self.finished = False
        self.last_tick = time.ticks_ms()
        self.alarm_files = self._find_alarm_files()
        self.alarm_index = self._load_alarm_choice()
        self.alarm = AlarmPlayer(self.current_alarm_path())
        self.buttons = []
        self.running_alarm = False
        self.last_alarm_error = ""

    def _find_alarm_files(self):
        files = []
        seen = set()
        # Prefer app directory (cwd), fall back to /sd root for compatibility.
        dirs = ['.']
        try:
            app_dir = globals().get('__app_dir__') or os.getcwd()
            if app_dir and app_dir not in dirs:
                dirs.append(app_dir)
        except Exception:
            pass
        for d in dirs:
            try:
                for name in os.listdir(d):
                    lname = name.lower()
                    if not (lname.startswith('alarm') and lname.endswith('.wav')):
                        continue
                    base = lname
                    if base in seen:
                        continue
                    seen.add(base)
                    if d in ('.', ''):
                        path = name
                    else:
                        path = d.rstrip('/') + '/' + name
                    files.append(path)
            except Exception:
                pass
        # sort by number if possible (alarm1.wav, alarm2.wav, ...), then others
        def key(p):
            name = p.split('/')[-1].lower().replace('alarm', '').replace('.wav', '')
            if name == '':
                return (1, 0, 'alarm.wav')
            try:
                return (0, int(name), '')
            except Exception:
                return (1, 999, name)
        files.sort(key=key)
        if not files:
            files = ['alarm.wav']
        return files

    def _load_alarm_choice(self):
        try:
            with open(self.CONFIG_PATH) as f:
                saved = f.read().strip()
            for i, p in enumerate(self.alarm_files):
                if p == saved or p.split('/')[-1] == saved:
                    return i
        except Exception:
            pass
        return 0

    def _save_alarm_choice(self):
        try:
            with open(self.CONFIG_PATH, 'w') as f:
                f.write(self.current_alarm_path())
        except Exception:
            pass

    def current_alarm_path(self):
        if not self.alarm_files:
            return 'alarm.wav'
        return self.alarm_files[self.alarm_index % len(self.alarm_files)]

    def current_alarm_name(self):
        p = self.current_alarm_path()
        return p.split('/')[-1]

    def next_alarm(self):
        if self.alarm_files:
            self.alarm_index = (self.alarm_index + 1) % len(self.alarm_files)
        self.alarm.deinit()
        self.alarm = AlarmPlayer(self.current_alarm_path())
        self._save_alarm_choice()

    def set_minutes(self, minutes):
        self.total_ms = int(minutes * 60 * 1000)
        self.remaining_ms = self.total_ms
        self.running = False
        self.finished = False
        self.running_alarm = False

    def start_pause(self):
        if self.finished:
            # restart same timer
            self.remaining_ms = self.total_ms
            self.finished = False
        if self.remaining_ms <= 0:
            self.remaining_ms = self.total_ms
        self.running = not self.running
        self.last_tick = time.ticks_ms()

    def reset(self):
        self.remaining_ms = self.total_ms
        self.running = False
        self.finished = False
        self.running_alarm = False

    def tick(self):
        if not self.running or self.finished:
            return
        now = time.ticks_ms()
        dt = time.ticks_diff(now, self.last_tick)
        if dt <= 0:
            return
        self.last_tick = now
        self.remaining_ms -= dt
        if self.remaining_ms <= 0:
            self.remaining_ms = 0
            self.running = False
            self.finished = True

    def fmt_time(self, ms):
        total_s = max(0, int((ms + 999) // 1000))
        m = total_s // 60
        s = total_s % 60
        return "%02d:%02d" % (m, s)

    def build_buttons(self):
        self.buttons = []
        # preset buttons (2 rows x 5 cols)
        labels = []
        for v in self.PRESETS_MIN:
            if float(v) == int(v):
                labels.append("%d min" % int(v))
            else:
                labels.append(("%g min" % v))
        values = list(self.PRESETS_MIN)
        x0, y0 = 10, 250
        cols = 5
        w, h, gapx, gapy = 86, 48, 6, 8
        for i, (lab, val) in enumerate(zip(labels, values)):
            r = i // cols
            c = i % cols
            x = x0 + c * (w + gapx)
            y = y0 + r * (h + gapy)
            self.buttons.append(Button(x, y, w, h, lab, ("preset", val), bg=BTN))

        # control buttons
        self.buttons.append(Button(14, 368, 106, 48, "START/PAUSE", "start_pause", bg=rgb(40, 110, 70)))
        self.buttons.append(Button(128, 368, 80, 48, "RESET", "reset", bg=rgb(110, 70, 40)))
        self.buttons.append(Button(216, 368, 120, 48, "SOUND", "next_alarm", bg=rgb(60, 70, 120)))
        self.buttons.append(Button(344, 368, 116, 48, "EXIT", "exit", bg=rgb(80, 40, 40)))

    def draw(self):
        fb.fill(PANEL)
        fb.rect(6, 6, 468, 468, CYAN)
        fb.text("EGG TIMER", 190, 18, WHITE)
        fb.text("Select preset and press START", 120, 40, GRAY)

        # timer display
        fb.fill_rect(20, 65, 440, 150, BLACK)
        fb.rect(20, 65, 440, 150, CYAN)
        t = self.fmt_time(self.remaining_ms)
        color = RED if self.finished else (GREEN if self.running else YELLOW)
        # 7-segment clock digits
        digit_w, digit_h, thick, gap = 46, 96, 7, 8
        # width: 4 digits + colon
        total_w = (4 * digit_w) + (thick*2 + 4) + (4 * gap)
        tx = 20 + (440 - total_w) // 2
        ty = 90
        draw_clock_text(fb, tx, ty, t, digit_w, digit_h, thick, color, BLACK, gap=gap)

        status = "FINISHED!" if self.finished else ("RUNNING" if self.running else "PAUSED")
        fb.text("Status: " + status, 30, 218, color)
        total_s = int(self.total_ms // 1000)
        tm = total_s // 60
        ts = total_s % 60
        total_txt = ("%d min" % tm) if ts == 0 else ("%d:%02d min" % (tm, ts))
        fb.text("Preset: " + total_txt, 300, 218, GRAY)
        fb.text("Sound: " + self.current_alarm_name()[:18], 30, 234, CYAN)

        for b in self.buttons:
            b.draw()
        d.show()

    def handle_action(self, action):
        now = time.ticks_ms()
        last = getattr(self, '_last_action_ms', 0)
        if time.ticks_diff(now, last) < 250:
            return True
        self._last_action_ms = now
        if action == "exit":
            return False
        if action == "start_pause":
            self.start_pause()
        elif action == "reset":
            self.reset()
        elif action == "next_alarm":
            self.next_alarm()
            # Show selected alarm name, then play a short preview sample.
            self.draw()
            if hw:
                while hw.touch_read() is not None:
                    time.sleep_ms(20)
            self.alarm.play_preview(should_stop=lambda: hw.touch_read() is not None if hw else False)
            if hw:
                while hw.touch_read() is not None:
                    time.sleep_ms(20)
        elif isinstance(action, tuple) and action[0] == "preset":
            self.set_minutes(action[1])
        self.draw()
        return True

    def run(self):
        try:
            if hw:
                hw.touch_init()
        except Exception:
            pass
        self.build_buttons()
        self.draw()
        last_shown = self.fmt_time(self.remaining_ms)
        last_status = (self.running, self.finished)

        while True:
            # tick timer
            was_finished = self.finished
            self.tick()

            if self.finished and not was_finished:
                self.draw()
                last_shown = self.fmt_time(self.remaining_ms)
                last_status = (self.running, self.finished)
                # play alarm; allow touch to stop
                self.running_alarm = True
                self.alarm.play_end_sound(should_stop=lambda: hw.touch_read() is not None if hw else False)
                self.running_alarm = False
                # drain touch after alarm
                if hw:
                    while hw.touch_read() is not None:
                        time.sleep_ms(20)
                self.draw()
                last_shown = self.fmt_time(self.remaining_ms)
                last_status = (self.running, self.finished)

            # redraw only when displayed time/status changes (avoids flicker)
            shown = self.fmt_time(self.remaining_ms)
            status = (self.running, self.finished)
            if shown != last_shown or status != last_status:
                self.draw()
                last_shown = shown
                last_status = status

            # wait for touch briefly
            p = hw.touch_wait(timeout_ms=200, poll_ms=20) if hw else None
            if p is None:
                continue
            x, y = p
            for b in self.buttons:
                if b.contains(x, y):
                    if not self.handle_action(b.action):
                        self.alarm.deinit()
                        try:
                            fb.fill(BLACK); d.show()
                        except Exception:
                            pass
                        return
                    last_shown = self.fmt_time(self.remaining_ms)
                    last_status = (self.running, self.finished)
                    # small debounce
                    time.sleep_ms(120)
                    break
            else:
                # ignore touches outside buttons (no redraw/flicker)
                pass


def main():
    app = EggTimerApp()
    app.run()


try:
    main()
except Exception as e:
    try:
        fb.fill(BLACK)
        fb.text("Egg timer error:", 10, 10, RED)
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
            hw.touch_init(); hw.touch_wait(timeout_ms=15000)
    except Exception:
        pass
