"""RPN calculator - touch RPN calculator with numeric/alpha keyboards"""
# color: #46AA5A
# RPN Calculator for Guition ESP32-4848S040C (480x480 ST7701)
# Run from launcher (provides d, fb, hw) or standalone.
# Touch UI: upper stack/input display, lower keyboard.

import math
import time

try:
    import hw
except Exception:
    hw = None

# When launched by launcher, d/fb are provided in globals.
try:
    d  # noqa: F821
    fb  # noqa: F821
except NameError:
    from esp32_4848s040 import DPI  # type: ignore
    d = DPI()
    fb = d.fbuf


# --- colors (RGB565) ---------------------------------------------------------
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
BTN_OP = rgb(70, 90, 140)
BTN_FN = rgb(90, 55, 55)
BTN_ENTER = rgb(40, 120, 70)
BTN_BORDER = rgb(100, 120, 150)
RED = rgb(255, 90, 90)
ORANGE = rgb(255, 180, 60)
TEXT_SCALE = 3


class RPNEngine:
    """RPN calculator engine. Stack holds floats; input is current text."""

    def __init__(self):
        self.stack = []
        self.input = ""
        self.error = ""

    def push_input(self):
        if self.input == "" or self.input == "-":
            return False
        try:
            val = float(self.input)
            self.stack.append(val)
            self.input = ""
            self.error = ""
            return True
        except Exception:
            self.error = "bad number"
            return False

    def enter(self):
        if self.input:
            return self.push_input()
        # duplicate top if no input
        if self.stack:
            self.stack.append(self.stack[-1])
            self.error = ""
            return True
        return False

    def edit(self, ch):
        self.error = ""
        if ch == "back":
            self.input = self.input[:-1]
            return
        if ch == "+/-":
            if self.input.startswith("-"):
                self.input = self.input[1:]
            elif self.input:
                self.input = "-" + self.input
            else:
                self.input = "-"
            return
        if ch == ".":
            if "." not in self.input:
                self.input = ("0" if self.input in ("", "-") else self.input) + "."
            return
        if ch.isdigit():
            if self.input == "0":
                self.input = ch
            else:
                self.input += ch

    def _arity1(self, fn):
        if self.input:
            self.push_input()
        if len(self.stack) < 1:
            self.error = "need 1 arg"
            return
        x = self.stack.pop()
        try:
            self.stack.append(float(fn(x)))
            self.error = ""
        except Exception as e:
            self.stack.append(x)
            self.error = "math err"

    def _arity2(self, fn):
        if self.input:
            self.push_input()
        if len(self.stack) < 2:
            self.error = "need 2 args"
            return
        b = self.stack.pop()
        a = self.stack.pop()
        try:
            self.stack.append(float(fn(a, b)))
            self.error = ""
        except Exception:
            self.stack.append(a)
            self.stack.append(b)
            self.error = "math err"

    def op(self, name):
        self.error = ""
        if name == "+":
            self._arity2(lambda a, b: a + b)
        elif name == "-":
            self._arity2(lambda a, b: a - b)
        elif name == "*":
            self._arity2(lambda a, b: a * b)
        elif name == "/":
            def div(a, b):
                if b == 0:
                    raise ZeroDivisionError()
                return a / b
            self._arity2(div)
        elif name == "swap":
            if self.input:
                self.push_input()
            if len(self.stack) < 2:
                self.error = "need 2 args"
                return
            self.stack[-1], self.stack[-2] = self.stack[-2], self.stack[-1]
        elif name == "drop":
            if self.input:
                self.input = ""
                return
            if self.stack:
                self.stack.pop()
            else:
                self.error = "empty"
        elif name == "clear":
            self.stack = []
            self.input = ""
            self.error = ""
        elif name == "sin":
            self._arity1(math.sin)
        elif name == "cos":
            self._arity1(math.cos)
        elif name == "tan":
            self._arity1(math.tan)
        elif name == "sqrt":
            self._arity1(math.sqrt)
        else:
            self.error = "unknown: %s" % name

    def submit_text(self, text):
        """Submit alpha-mode command/text: number, or function name."""
        t = (text or "").strip()
        if not t:
            return
        # allow multiple tokens like "1 sin"
        for tok in t.replace(",", " ").split():
            self._submit_token(tok)

    def _submit_token(self, tok):
        # number?
        try:
            if tok.lower() not in ("sin", "cos", "tan", "sqrt", "pi", "e"):
                # try parse number
                val = float(tok)
                if self.input:
                    self.push_input()
                self.stack.append(val)
                self.error = ""
                return
        except Exception:
            pass
        low = tok.lower()
        if low == "pi":
            if self.input:
                self.push_input()
            self.stack.append(math.pi)
            self.error = ""
        elif low == "e":
            if self.input:
                self.push_input()
            self.stack.append(math.e)
            self.error = ""
        elif low in ("sin", "cos", "tan", "sqrt", "swap", "drop", "clear"):
            self.op(low)
        elif low in ("+", "-", "*", "/"):
            self.op(low)
        else:
            self.error = "unknown: %s" % tok


def draw_text(text, x, y, color, scale=1):
    if scale == 1:
        fb.text(str(text), x, y, color)
        return
    try:
        import framebuf
    except Exception:
        fb.text(str(text), x, y, color)
        return
    buf = bytearray(8 * 8 * 2)
    tmp = framebuf.FrameBuffer(buf, 8, 8, framebuf.RGB565)
    cx = x
    for ch in str(text):
        tmp.fill(0)
        tmp.text(ch, 0, 0, color)
        for yy in range(8):
            for xx in range(8):
                if tmp.pixel(xx, yy) != 0:
                    fb.fill_rect(cx + xx * scale, y + yy * scale, scale, scale, color)
        cx += 8 * scale


def fmt_num(v):
    try:
        if isinstance(v, int):
            return str(v)
        if abs(v - int(v)) < 1e-9 and abs(v) < 1e12:
            return str(int(v))
        s = ("%.10g" % v)
        return s
    except Exception:
        return str(v)


class Button:
    def __init__(self, x, y, w, h, label, action=None, bg=BTN, fg=WHITE):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.label = label
        self.action = action or label
        self.bg = bg
        self.fg = fg

    def contains(self, px, py):
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def draw(self):
        fb.fill_rect(self.x, self.y, self.w, self.h, self.bg)
        fb.rect(self.x, self.y, self.w, self.h, BTN_BORDER)
        text = self.label
        scale = TEXT_SCALE
        # Pick largest scale that fits (down to 1)
        while scale > 1 and (len(text) * 8 * scale > self.w - 2 or 8 * scale > self.h - 2):
            scale -= 1
        text_w = len(text) * 8 * scale
        text_h = 8 * scale
        tx = self.x + max(2, (self.w - text_w) // 2)
        ty = self.y + max(2, (self.h - text_h) // 2)
        draw_text(text, tx, ty, self.fg, scale=scale)


class CalculatorApp:
    def __init__(self):
        self.engine = RPNEngine()
        self.mode = "num"  # num | alpha
        self.alpha_text = ""
        self.buttons = []
        self.running = True

    def build_buttons(self):
        self.buttons = []
        if self.mode == "num":
            self._build_num_buttons()
        else:
            self._build_alpha_buttons()

    def _build_num_buttons(self):
        # 5 columns x 5 rows in lower area
        x0, y0 = 8, 230
        w, h, gap = 86, 44, 6
        rows = [
            [("7","7"), ("8","8"), ("9","9"), ("/","/"), ("DROP","drop")],
            [("4","4"), ("5","5"), ("6","6"), ("*","*"), ("SWAP","swap")],
            [("1","1"), ("2","2"), ("3","3"), ("-","-"), ("CLR","clear")],
            [("0","0"), (".","."), ("+/-","+/-"), ("+"," +"), ("ENTER","enter")],
            [("ABC","mode_alpha"), ("SIN","sin"), ("COS","cos"), ("BS","back"), ("EXIT","exit")],
        ]
        # fix "+" label
        rows[3][3] = ("+","+")

        for r, row in enumerate(rows):
            for c, (label, action) in enumerate(row):
                x = x0 + c * (w + gap)
                y = y0 + r * (h + gap)
                bg = BTN
                if action in ("+", "-", "*", "/"):
                    bg = BTN_OP
                if action in ("drop", "swap", "clear", "back"):
                    bg = BTN_FN
                if action == "enter":
                    bg = BTN_ENTER
                if action == "exit":
                    bg = rgb(80, 40, 40)
                if action == "mode_alpha":
                    bg = rgb(60, 60, 100)
                if action in ("sin","cos"):
                    bg = rgb(50, 80, 90)
                self.buttons.append(Button(x, y, w, h, label, action, bg=bg))

    def _build_alpha_buttons(self):
        x0, y0 = 6, 230
        w, h, gap = 42, 40, 4
        rows = [
            list("1234567890"),
            list("QWERTYUIOP"),
            list("ASDFGHJKL"),
            list("ZXCVBNM._-"),
        ]
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                x = x0 + c * (w + gap)
                y = y0 + r * (h + gap)
                self.buttons.append(Button(x, y, w, h, ch, "char:" + ch, bg=BTN))

        # bottom row controls
        y = y0 + 4 * (h + gap)
        bw = 70
        controls = [
            ("123", "mode_num", rgb(60, 60, 100)),
            ("SPACE", "space", BTN_FN),
            ("BS", "back_alpha", BTN_FN),
            ("SIN", "func:sin", rgb(50, 80, 90)),
            ("COS", "func:cos", rgb(50, 80, 90)),
            ("ENTER", "enter_alpha", BTN_ENTER),
        ]
        x = 6
        for label, action, bg in controls:
            ww = bw if label not in ("123", "BS") else 52
            if label == "ENTER":
                ww = 80
            if label == "SPACE":
                ww = 84
            self.buttons.append(Button(x, y, ww, h, label, action, bg=bg))
            x += ww + 4
        # exit button
        self.buttons.append(Button(420, y, 54, h, "EXIT", "exit", bg=rgb(80, 40, 40)))

    def draw_display(self):
        s = max(1, min(TEXT_SCALE, 3))  # clamp display scale to keep layout usable
        fb.fill_rect(0, 0, 480, 226, PANEL)
        fb.rect(4, 4, 472, 218, CYAN)
        draw_text("RPN CALCULATOR", 10, 8, CYAN, scale=s)
        mode_label = "MODE:" + ("NUM" if self.mode == "num" else "ALPHA")
        mode_x = 470 - len(mode_label) * 8 * s
        draw_text(mode_label, mode_x, 8, YELLOW, scale=s)

        # show stack (last entries) + input line
        lines = []
        stack = self.engine.stack
        show_n = 7
        start = max(0, len(stack) - show_n)
        for i in range(start, len(stack)):
            lines.append(("%d:" % (i + 1), fmt_num(stack[i]), WHITE))
        # current input
        if self.mode == "alpha":
            inp = "> " + self.alpha_text + "_"
            lines.append(("in:", inp, GREEN))
        else:
            inp = self.engine.input if self.engine.input else "_"
            lines.append(("in:", inp, GREEN))

        # keep last lines that fit
        line_h = 8 * s + 4
        max_lines = max(1, (204 - 34) // line_h)
        lines = lines[-max_lines:]
        y = 34
        label_w = 5 * 8 * s
        value_x = 12 + label_w
        max_chars = max(6, (468 - value_x) // (8 * s))
        for label, value, color in lines:
            fb.fill_rect(10, y, 460, line_h, PANEL)
            draw_text(label, 12, y + 2, GRAY, scale=s)
            draw_text(str(value)[:max_chars], value_x, y + 2, color, scale=s)
            y += line_h

        # error / help (keep scale 1 to fit long messages)
        if self.engine.error:
            fb.fill_rect(10, 204, 460, 16, PANEL)
            fb.text(("ERR: " + self.engine.error)[:56], 12, 206, RED)
        else:
            fb.text("Tap keys. ENTER pushes/dups. ABC for text cmds.", 12, 206, GRAY)

    def draw_keyboard(self):
        fb.fill_rect(0, 226, 480, 254, DARK)
        for b in self.buttons:
            b.draw()

    def draw(self):
        self.draw_display()
        self.draw_keyboard()
        d.show()

    def handle_action(self, action):
        e = self.engine
        if action == "exit":
            self.running = False
            return
        if action == "mode_alpha":
            # push pending input before switching
            if e.input:
                e.push_input()
            self.mode = "alpha"
            self.alpha_text = ""
            self.build_buttons()
            self.draw()
            return
        if action == "mode_num":
            self.mode = "num"
            self.alpha_text = ""
            self.build_buttons()
            self.draw()
            return

        if self.mode == "num":
            if action == "enter":
                e.enter()
            elif action == "back":
                e.edit("back")
            elif action in ("+", "-", "*", "/", "swap", "drop", "clear", "sin", "cos"):
                e.op(action)
            elif action in (".", "+/-"):
                e.edit(action)
            elif action.isdigit():
                e.edit(action)
            self.draw()
            return

        # alpha mode
        if action.startswith("char:"):
            ch = action[5:]
            if len(self.alpha_text) < 40:
                self.alpha_text += ch.lower() if ch.isalpha() else ch
        elif action == "space":
            if len(self.alpha_text) < 40:
                self.alpha_text += " "
        elif action == "back_alpha":
            self.alpha_text = self.alpha_text[:-1]
        elif action.startswith("func:"):
            fn = action[5:]
            # insert function name as token
            if self.alpha_text and not self.alpha_text.endswith(" "):
                self.alpha_text += " "
            self.alpha_text += fn
        elif action == "enter_alpha":
            txt = self.alpha_text.strip()
            if txt:
                e.submit_text(txt)
            self.alpha_text = ""
        self.draw()

    def run(self):
        if hw:
            hw.touch_init()
        self.build_buttons()
        self.draw()
        while self.running:
            p = None
            if hw:
                p = hw.touch_wait(timeout_ms=5000, poll_ms=30)
            else:
                time.sleep_ms(200)
            if p is None:
                continue
            x, y = p
            for b in self.buttons:
                if b.contains(x, y):
                    self.handle_action(b.action)
                    break


def main():
    app = CalculatorApp()
    app.run()
    # clear screen on exit
    try:
        fb.fill(BLACK)
        d.show()
    except Exception:
        pass


if __name__ == "__main__" or True:
    main()
