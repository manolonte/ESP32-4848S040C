"""Lichess chess - play on Lichess from ESP32"""
# color: #8C50D2
# Chess client for Guition ESP32-4848S040C (480x480 ST7701)
# Uses Lichess Board API. Requires WiFi connected and lichess_token file.
# Touch: select piece then destination. Bottom buttons: resign/draw/takeback.

import sys
import time
import os
import gc

try:
    import urequests as requests
except Exception:
    try:
        import requests
    except Exception:
        requests = None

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
    import ssl as _ssl
except Exception:
    _ssl = None

try:
    import hw
except Exception:
    hw = None

def log(msg):
    # Debug logging disabled (file I/O on flash/SD can block on this board).
    return

try:
    import network
except Exception:
    network = None

# globals provided by launcher
try:
    d  # noqa
    fb  # noqa
except NameError:
    from esp32_4848s040 import DPI
    d = DPI()
    fb = d.fbuf

# --- config ------------------------------------------------------------------
LICHESS_HOST = "lichess.org"
LICHESS_API = "https://lichess.org/api"
TOKEN_PATHS = ("lichess_token", "/sd/lichess_token", "/lichess_token")

BOARD_X = 20
BOARD_Y = 58
SQ = 52  # 8*52 = 416
BOARD_SIZE = SQ * 8

# colors
BLACK = 0x0000
WHITE = 0xFFFF
GREEN = 0x07E0
RED = 0xF800
CYAN = 0x07FF
YELLOW = 0xFFE0
GRAY = 0x8410
DARK = 0x2104
LIGHT_SQ = 0xD5D0
DARK_SQ = 0x6A4A
SEL_SQ = 0xFEA0
LAST_SQ_L = 0xCF66
LAST_SQ_D = 0x96A4

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"

# --- helpers -----------------------------------------------------------------

def rgb(r, g, b):
    if hw:
        return hw.rgb(r, g, b)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def wifi_connected():
    if hw:
        return hw.wifi_is_connected()
    try:
        wlan = network.WLAN(network.STA_IF)
        return wlan.active() and wlan.isconnected()
    except Exception:
        return False


def touch_init():
    if hw:
        return hw.touch_init()
    return None


def wait_tap(timeout_ms=None):
    if hw:
        return hw.touch_wait(timeout_ms=timeout_ms)
    return None


def center_text(text, y, color, bg=None):
    x = max(0, (480 - len(text) * 8) // 2)
    if bg is not None:
        fb.fill_rect(0, y - 1, 480, 10, bg)
    fb.text(text, x, y, color)


def draw_button(x, y, w, h, label, bg=None, border=GRAY, fg=WHITE):
    if bg is None:
        bg = rgb(40, 40, 60)
    fb.fill_rect(x, y, w, h, bg)
    fb.rect(x, y, w, h, border)
    tx = x + max(0, (w - len(label) * 8) // 2)
    ty = y + max(0, (h - 8) // 2)
    fb.text(label, tx, ty, fg)


def in_rect(x, y, rx, ry, rw, rh):
    return rx <= x < rx + rw and ry <= y < ry + rh


def msg(title, lines, color=WHITE):
    fb.fill(BLACK)
    center_text(title, 20, color)
    y = 60
    for line in lines[:16]:
        fb.text(str(line)[:58], 10, y, WHITE)
        y += 18
    d.show()


def load_token():
    for p in TOKEN_PATHS:
        try:
            with open(p) as f:
                t = f.read().strip()
            if t:
                return t
        except Exception:
            pass
    return None

# --- Lichess API -------------------------------------------------------------
def _headers(token):
    return {
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "esp32-chess/1.0",
    }


def _read_http_response(sock):
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = sock.read(512)
        if not chunk:
            break
        buf += chunk
        if len(buf) > 8192:
            break
    if b"\r\n\r\n" not in buf:
        return 0, {}, buf.decode("utf-8", "ignore")
    head, rest = buf.split(b"\r\n\r\n", 1)
    lines = head.split(b"\r\n")
    status = 0
    if lines:
        parts = lines[0].split(b" ", 2)
        if len(parts) >= 2:
            try:
                status = int(parts[1])
            except Exception:
                status = 0
    headers = {}
    for line in lines[1:]:
        if b":" in line:
            k, v = line.split(b":", 1)
            headers[k.strip().lower().decode()] = v.strip().decode()
    body = rest
    # read remaining body
    if headers.get("transfer-encoding", "").lower() == "chunked":
        # simple chunked decoder
        out = b""
        tmp = rest
        while True:
            while b"\r\n" not in tmp:
                chunk = sock.read(512)
                if not chunk:
                    return status, headers, out.decode("utf-8", "ignore")
                tmp += chunk
            size_line, tmp = tmp.split(b"\r\n", 1)
            try:
                size = int(size_line.split(b";", 1)[0], 16)
            except Exception:
                size = 0
            if size == 0:
                break
            while len(tmp) < size + 2:
                chunk = sock.read(512)
                if not chunk:
                    break
                tmp += chunk
            out += tmp[:size]
            tmp = tmp[size + 2:]
        body = out
    else:
        cl = headers.get("content-length")
        if cl:
            try:
                need = int(cl)
            except Exception:
                need = None
        else:
            need = None
        if need is not None:
            while len(body) < need:
                chunk = sock.read(512)
                if not chunk:
                    break
                body += chunk
            body = body[:need]
        else:
            # connection close / unknown length
            while True:
                chunk = sock.read(512)
                if not chunk:
                    break
                body += chunk
                if len(body) > 32768:
                    break
    try:
        return status, headers, body.decode("utf-8", "ignore")
    except Exception:
        return status, headers, str(body)


def _raw_https_request_once(method, path, token, data=None, accept="application/json"):
    if socket is None:
        raise RuntimeError("no socket")
    addr = socket.getaddrinfo(LICHESS_HOST, 443)[0][-1]
    s = socket.socket()
    ss = None
    try:
        try:
            s.settimeout(8)
        except Exception:
            pass
        s.connect(addr)
        ss = _wrap_tls(s, LICHESS_HOST)
        try:
            ss.settimeout(8)
        except Exception:
            pass
        body = data.encode() if isinstance(data, str) else (data or b"")
        req = "%s %s HTTP/1.0\r\nHost: %s\r\nAuthorization: Bearer %s\r\nAccept: %s\r\nUser-Agent: esp32-chess/1.0\r\n" % (
            method, path, LICHESS_HOST, token, accept)
        if body:
            req += "Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n" % len(body)
        req += "Connection: close\r\n\r\n"
        ss.write(req.encode() + body)
        status, headers, text = _read_http_response(ss)
        return status, text
    finally:
        try:
            if ss is not None:
                ss.close()
        except Exception:
            pass
        try:
            if ss is not s:
                s.close()
        except Exception:
            pass


def raw_https_request(method, path, token, data=None, accept="application/json"):
    log('http %s %s' % (method, path))
    last = None
    for attempt in range(2):
        try:
            status, text = _raw_https_request_once(method, path, token, data=data, accept=accept)
            log('http status %s len=%s' % (status, len(text) if text else 0))
            # retry on transient server/empty responses
            if status in (0, 429, 500, 502, 503, 504) and attempt < 1:
                last = RuntimeError("HTTP %s" % status)
                time.sleep_ms(300)
                continue
            return status, text
        except Exception as e:
            last = e
            log('http err %s' % e)
            time.sleep_ms(300)
    if last:
        raise last
    raise RuntimeError("http failed")


def api_post(token, path, data=None):
    # Use raw HTTPS (urequests hangs on some MicroPython/ESP32-S3 builds).
    status, txt = raw_https_request("POST", "/api" + path if not path.startswith("/api/") else path, token, data=data)
    if status < 200 or status >= 300:
        raise RuntimeError("HTTP %s: %s" % (status, txt[:120]))
    try:
        return json.loads(txt)
    except Exception:
        return txt


def api_get_json(token, path):
    status, txt = raw_https_request("GET", "/api" + path if not path.startswith("/api/") else path, token, data=None)
    if status < 200 or status >= 300:
        raise RuntimeError("HTTP %s: %s" % (status, txt[:120]))
    return json.loads(txt)

def _wrap_tls(sock, server_hostname):
    if not _ssl:
        return sock
    try:
        ctx = _ssl.SSLContext(_ssl.PROTOCOL_TLS_CLIENT)
        try:
            ctx.verify_mode = _ssl.CERT_NONE
        except Exception:
            pass
        try:
            ctx.check_hostname = False
        except Exception:
            pass
        return ctx.wrap_socket(sock, server_hostname=server_hostname)
    except Exception:
        try:
            return _ssl.wrap_socket(sock, server_hostname=server_hostname)
        except TypeError:
            return _ssl.wrap_socket(sock)


def stream_game_lines(token, game_id):
    """Yield ndjson lines from board game stream. Simple generator using raw socket."""
    log('open_stream %s' % game_id)
    if socket is None:
        raise RuntimeError("no socket")
    addr = socket.getaddrinfo(LICHESS_HOST, 443)[0][-1]
    s = socket.socket()
    try:
        try:
            s.settimeout(15)
        except Exception:
            pass
        s.connect(addr)
        s = _wrap_tls(s, LICHESS_HOST)
        try:
            s.settimeout(60)
        except Exception:
            pass
        req = (
            "GET /api/board/game/stream/%s HTTP/1.1\r\n"
            "Host: %s\r\n"
            "Authorization: Bearer %s\r\n"
            "Accept: application/x-ndjson\r\n"
            "User-Agent: esp32-chess/1.0\r\n"
            "Connection: close\r\n\r\n"
        ) % (game_id, LICHESS_HOST, token)
        s.write(req.encode())
        log('stream req sent')
        # read headers
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = s.read(256)
            if not chunk:
                return
            buf += chunk
            if len(buf) > 4096:
                break
        header, rest = buf.split(b"\r\n\r\n", 1)
        # check status
        first = header.split(b"\r\n", 1)[0]
        if b"200" not in first:
            raise RuntimeError(first.decode('utf-8', 'ignore')[:80])
        # yield lines from rest + following
        pending = rest
        while True:
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                line = line.strip()
                if line:
                    # handle chunked encoding sizes
                    if all(c in b"0123456789abcdefABCDEF" for c in line) and len(line) < 8:
                        continue
                    try:
                        yield json.loads(line.decode('utf-8'))
                    except Exception:
                        pass
            try:
                chunk = s.read(512)
            except OSError:
                # read timeout on idle stream: keep waiting
                continue
            if not chunk:
                line = pending.strip()
                if line:
                    try:
                        yield json.loads(line.decode('utf-8'))
                    except Exception:
                        pass
                return
            pending += chunk
    finally:
        try:
            s.close()
        except Exception:
            pass

def stream_events_once(token, timeout_s=15):
    """Read incoming events stream briefly to find gameStart. Returns event or None."""
    if socket is None:
        return None
    addr = socket.getaddrinfo(LICHESS_HOST, 443)[0][-1]
    s = socket.socket()
    try:
        try:
            s.settimeout(timeout_s)
        except Exception:
            pass
        s.connect(addr)
        s = _wrap_tls(s, LICHESS_HOST)
        try:
            s.settimeout(timeout_s)
        except Exception:
            pass
        req = (
            "GET /api/stream/event HTTP/1.1\r\n"
            "Host: %s\r\n"
            "Authorization: Bearer %s\r\n"
            "Accept: application/x-ndjson\r\n"
            "User-Agent: esp32-chess/1.0\r\n"
            "Connection: close\r\n\r\n"
        ) % (LICHESS_HOST, token)
        s.write(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = s.read(256)
            if not chunk:
                return None
            buf += chunk
            if len(buf) > 4096:
                break
        header, rest = buf.split(b"\r\n\r\n", 1)
        first = header.split(b"\r\n", 1)[0]
        if b"200" not in first:
            return None
        pending = rest
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                if all(c in b"0123456789abcdefABCDEF" for c in line) and len(line) < 8:
                    continue
                try:
                    evt = json.loads(line.decode('utf-8'))
                    if evt.get('type') == 'gameStart':
                        return evt
                except Exception:
                    pass
            try:
                chunk = s.read(512)
            except Exception:
                break
            if not chunk:
                break
            pending += chunk
        return None
    finally:
        try:
            s.close()
        except Exception:
            pass

# --- chess model -------------------------------------------------------------
def parse_fen(fen):
    board = [None] * 64
    rows = fen.split()[0].split('/')
    for r, row in enumerate(rows):
        c = 0
        for ch in row:
            if ch.isdigit():
                c += int(ch)
            else:
                if 0 <= r < 8 and 0 <= c < 8:
                    board[r * 8 + c] = ch
                c += 1
    return board

def board_to_fen(board):
    rows = []
    for r in range(8):
        empty = 0
        row = ''
        for c in range(8):
            p = board[r*8+c]
            if p is None:
                empty += 1
            else:
                if empty:
                    row += str(empty); empty = 0
                row += p
        if empty:
            row += str(empty)
        rows.append(row)
    return '/'.join(rows)

def sq_name_to_idx(name):
    # name like 'e2'
    if not name or len(name) < 2:
        return None
    file = ord(name[0]) - ord('a')
    rank = int(name[1])
    if not (0 <= file < 8 and 1 <= rank <= 8):
        return None
    row = 8 - rank
    col = file
    return row * 8 + col

def idx_to_sq_name(idx):
    row = idx // 8
    col = idx % 8
    return chr(ord('a') + col) + str(8 - row)

def is_white_piece(p):
    return p is not None and p.isupper()

def is_black_piece(p):
    return p is not None and p.islower()

def piece_color(p):
    if p is None: return None
    return 'white' if p.isupper() else 'black'

def apply_uci_move(board, uci):
    """Apply UCI move like e2e4, e7e8q. Returns new board."""
    if not uci or len(uci) < 4:
        return board
    src = sq_name_to_idx(uci[0:2])
    dst = sq_name_to_idx(uci[2:4])
    if src is None or dst is None:
        return board
    b = board[:]
    piece = b[src]
    b[src] = None
    promo = uci[4] if len(uci) > 4 else None
    if promo:
        # promotion piece is lowercase in uci
        if piece and piece.isupper():
            b[dst] = promo.upper()
        else:
            b[dst] = promo.lower()
    else:
        b[dst] = piece
    # castling rook move
    if piece in ('K','k'):
        if uci == 'e1g1': b[7*8+7]=None; b[7*8+5]='R'
        elif uci == 'e1c1': b[7*8+0]=None; b[7*8+3]='R'
        elif uci == 'e8g8': b[0*8+7]=None; b[0*8+5]='r'
        elif uci == 'e8c8': b[0*8+0]=None; b[0*8+3]='r'
    # en passant capture (pawn moves diagonally to empty square)
    if piece in ('P','p') and src % 8 != dst % 8 and board[dst] is None:
        # capture pawn behind destination
        if piece == 'P':
            cap = dst + 8
        else:
            cap = dst - 8
        if 0 <= cap < 64:
            b[cap] = None
    return b

def find_king(board, color):
    target = 'K' if color == 'white' else 'k'
    for i,p in enumerate(board):
        if p == target:
            return i
    return None

# --- drawing -----------------------------------------------------------------
def piece_glyph(p):
    return {'K':'K','Q':'Q','R':'R','B':'B','N':'N','P':'P',
            'k':'K','q':'Q','r':'R','b':'B','n':'N','p':'P'}.get(p,'?')

def draw_piece(cx, cy, p):
    # cx,cy center of square
    if not p:
        return
    white = p.isupper()
    fill = WHITE if white else rgb(30,30,30)
    edge = BLACK if white else WHITE
    glyph = piece_glyph(p)
    # base shape by type
    t = p.upper()
    r = 16
    if t == 'P':
        # pawn: small circle + base
        fb.fill_rect(cx-8, cy+2, 16, 10, fill)
        fb.fill_rect(cx-6, cy-6, 12, 10, fill)
        fb.fill_rect(cx-4, cy-12, 8, 8, fill)
        fb.rect(cx-8, cy+2, 16, 10, edge)
        fb.rect(cx-6, cy-6, 12, 10, edge)
        fb.rect(cx-4, cy-12, 8, 8, edge)
    elif t == 'R':
        fb.fill_rect(cx-12, cy-14, 24, 28, fill)
        fb.fill_rect(cx-12, cy-16, 5, 5, fill)
        fb.fill_rect(cx-2, cy-16, 5, 5, fill)
        fb.fill_rect(cx+8, cy-16, 4, 5, fill)
        fb.rect(cx-12, cy-14, 24, 28, edge)
    elif t == 'N':
        fb.fill_rect(cx-10, cy-8, 20, 22, fill)
        fb.fill_rect(cx-10, cy-14, 14, 10, fill)
        fb.fill_rect(cx+2, cy-16, 8, 8, fill)
        fb.rect(cx-10, cy-8, 20, 22, edge)
        fb.rect(cx-10, cy-14, 14, 10, edge)
    elif t == 'B':
        fb.fill_rect(cx-10, cy+2, 20, 12, fill)
        fb.fill_rect(cx-7, cy-8, 14, 14, fill)
        fb.fill_rect(cx-4, cy-16, 8, 10, fill)
        fb.rect(cx-10, cy+2, 20, 12, edge)
        fb.rect(cx-7, cy-8, 14, 14, edge)
        fb.rect(cx-4, cy-16, 8, 10, edge)
        fb.line(cx, cy-18, cx, cy-14, edge)
    elif t == 'Q':
        fb.fill_rect(cx-12, cy+2, 24, 12, fill)
        fb.fill_rect(cx-10, cy-10, 20, 16, fill)
        fb.fill_rect(cx-12, cy-16, 4, 6, fill)
        fb.fill_rect(cx-4, cy-18, 4, 8, fill)
        fb.fill_rect(cx+4, cy-18, 4, 8, fill)
        fb.fill_rect(cx+10, cy-16, 2, 6, fill)
        fb.rect(cx-12, cy+2, 24, 12, edge)
        fb.rect(cx-10, cy-10, 20, 16, edge)
    elif t == 'K':
        fb.fill_rect(cx-12, cy+2, 24, 12, fill)
        fb.fill_rect(cx-10, cy-8, 20, 14, fill)
        fb.fill_rect(cx-3, cy-20, 6, 14, fill)
        fb.fill_rect(cx-7, cy-16, 14, 4, fill)
        fb.rect(cx-12, cy+2, 24, 12, edge)
        fb.rect(cx-10, cy-8, 20, 14, edge)
        fb.rect(cx-3, cy-20, 6, 14, edge)
    # letter overlay for clarity
    fg = BLACK if white else WHITE
    # small 2x-ish by drawing twice
    fb.text(glyph, cx-3, cy-2, fg)
    fb.text(glyph, cx-2, cy-2, fg)

def square_color(row, col, idx, selected_idx, last_move):
    light = ((row + col) % 2 == 0)
    base = LIGHT_SQ if light else DARK_SQ
    if last_move and idx in last_move:
        return LAST_SQ_L if light else LAST_SQ_D
    if selected_idx is not None and idx == selected_idx:
        return SEL_SQ
    return base

def draw_board(board, user_color='white', selected_idx=None, last_move=None, status='', info=''):
    fb.fill(BLACK)
    # top info
    fb.fill_rect(0, 0, 480, 56, rgb(15,15,20))
    center_text("LICHESS CHESS", 4, CYAN)
    fb.text(status[:58], 8, 22, YELLOW)
    fb.text(info[:58], 8, 38, GRAY)

    # board
    for row in range(8):
        for col in range(8):
            if user_color == 'white':
                bidx = row * 8 + col
                dr, dc = row, col
            else:
                bidx = (7-row) * 8 + (7-col)
                dr, dc = row, col
            x = BOARD_X + dc * SQ
            y = BOARD_Y + dr * SQ
            color = square_color(dr, dc, bidx, selected_idx, last_move)
            fb.fill_rect(x, y, SQ, SQ, color)
            p = board[bidx]
            if p:
                draw_piece(x + SQ//2, y + SQ//2, p)

    # border
    fb.rect(BOARD_X-1, BOARD_Y-1, BOARD_SIZE+2, BOARD_SIZE+2, GRAY)

    # coordinates
    for i in range(8):
        if user_color == 'white':
            file_ch = chr(ord('a') + i)
            rank_ch = str(8 - i)
        else:
            file_ch = chr(ord('h') - i)
            rank_ch = str(i + 1)
        fb.text(file_ch, BOARD_X + i*SQ + SQ//2 - 3, BOARD_Y + BOARD_SIZE + 2, GRAY)
        fb.text(rank_ch, BOARD_X - 12, BOARD_Y + i*SQ + SQ//2 - 4, GRAY)

    # bottom buttons
    draw_button(10, 440, 100, 34, "RESIGN", bg=rgb(90,30,30), border=RED)
    draw_button(130, 440, 100, 34, "DRAW", bg=rgb(60,50,20), border=YELLOW)
    draw_button(250, 440, 110, 34, "TAKEBACK", bg=rgb(30,50,80), border=CYAN)
    draw_button(380, 440, 90, 34, "EXIT", bg=rgb(50,50,50), border=GRAY)
    d.show()

def screen_to_board(x, y, user_color='white'):
    if x < BOARD_X or y < BOARD_Y or x >= BOARD_X + BOARD_SIZE or y >= BOARD_Y + BOARD_SIZE:
        return None
    dc = (x - BOARD_X) // SQ
    dr = (y - BOARD_Y) // SQ
    if not (0 <= dc < 8 and 0 <= dr < 8):
        return None
    if user_color == 'white':
        return dr * 8 + dc
    else:
        return (7-dr) * 8 + (7-dc)

# --- game logic --------------------------------------------------------------
def run_blocking_with_status(title, lines_prefix, fn):
    """Run fn() in a thread while updating elapsed time. Returns (ok, result_or_exc)."""
    state = {"done": False, "ok": False, "res": None}

    def worker():
        try:
            state["res"] = fn()
            state["ok"] = True
        except Exception as e:
            state["res"] = e
        state["done"] = True

    try:
        import _thread
        _thread.start_new_thread(worker, ())
    except Exception:
        try:
            return True, fn()
        except Exception as e:
            return False, e

    t0 = time.ticks_ms()
    while not state["done"]:
        elapsed = time.ticks_diff(time.ticks_ms(), t0) // 1000
        msg(title, lines_prefix + ["Elapsed: %ds" % elapsed, "If stuck >20s: press RST"], CYAN)
        time.sleep_ms(400)
    return state["ok"], state["res"]


def get_account(token):
    return api_get_json(token, "/account")

def get_rating(acct, perf='rapid'):
    try:
        return acct.get('perfs',{}).get(perf,{}).get('rating')
    except Exception:
        return None

def create_ai_game(token, level=3, color='random'):
    data = "level=%s&color=%s" % (level, color)
    return api_post(token, "/challenge/ai", data=data)

def create_seek(token, rated=False, color='random', minutes=10, increment=0):
    # seek uses streaming endpoint; easier to use /api/board/seek but it's streaming.
    # fallback: create open challenge not supported for board? use challenge/ai only for simplicity.
    # We'll use /api/board/seek via raw socket and wait for gameStart event.
    params = "rated=%s&color=%s&time=%s&increment=%s" % ('true' if rated else 'false', color, minutes, increment)
    # do a POST that may stream; read first gameStart from event stream instead.
    try:
        api_post(token, "/board/seek", data=params)
    except Exception:
        # seek endpoint may return streaming response which urequests can't handle well
        pass
    return None

def wait_for_game_start(token, timeout_s=60):
    return stream_events_once(token, timeout_s=timeout_s)

def resign_game(token, game_id):
    try:
        api_post(token, "/board/game/%s/resign" % game_id)
        return True
    except Exception:
        return False

def offer_draw(token, game_id):
    try:
        api_post(token, "/board/game/%s/draw/yes" % game_id)
        return True
    except Exception:
        return False

def takeback(token, game_id):
    try:
        api_post(token, "/board/game/%s/takeback/yes" % game_id)
        return True
    except Exception:
        return False

def make_move_api(token, game_id, uci):
    try:
        api_post(token, "/board/game/%s/move/%s" % (game_id, uci))
        return True, None
    except Exception as e:
        return False, str(e)

def parse_game_full(evt):
    # gameFull event
    game_id = evt.get('id')
    state = evt.get('state', {})
    white = evt.get('white', {})
    black = evt.get('black', {})
    rated = evt.get('rated', False)
    variant = evt.get('variant',{}).get('name','')
    # player color
    my_color = None
    # In board API, the stream is from our perspective; white/black contain aiLevel or id
    return {
        'id': game_id,
        'state': state,
        'white': white,
        'black': black,
        'rated': rated,
        'variant': variant,
    }

def moves_from_state(state):
    ms = state.get('moves', '')
    ms = ms.strip()
    return ms.split() if ms else []

def game_status(state):
    return state.get('status', '*')

def winner_of(state):
    return state.get('winner')

def player_name(p):
    if not p:
        return '?'
    if p.get('aiLevel'):
        return 'AI lv%s' % p.get('aiLevel')
    return p.get('name') or p.get('id') or p.get('user',{}).get('name') or '?'

def player_rating(p):
    if not p:
        return None
    return p.get('rating')

# --- menus -------------------------------------------------------------------
def menu_screen(title, options, subtitle=''):
    # options: list of (label, value)
    sel = None
    while sel is None:
        fb.fill(BLACK)
        fb.rect(8, 8, 464, 464, CYAN)
        center_text(title[:40], 24, WHITE)
        if subtitle:
            center_text(subtitle[:50], 44, GRAY)
        y = 90
        btns = []
        for i,(label,val) in enumerate(options):
            bh = 46
            by = y + i*(bh+10)
            if by > 420:
                break
            draw_button(60, by, 360, bh, label, bg=rgb(35,50,75), border=rgb(90,140,220), fg=WHITE)
            btns.append((60, by, 360, bh, val))
        draw_button(160, 430, 160, 36, "CANCEL", bg=rgb(60,40,40), border=RED)
        d.show()
        p = wait_tap(timeout_ms=30000)
        if p is None:
            continue
        x,y = p
        if in_rect(x,y,160,430,160,36):
            return None
        for (bx,by,bw,bh,val) in btns:
            if in_rect(x,y,bx,by,bw,bh):
                return val
    return sel

def choose_side():
    return menu_screen("CHOOSE SIDE", [
        ("White", "white"),
        ("Black", "black"),
        ("Random", "random"),
    ], "Select your color")

def choose_mode():
    return menu_screen("MATCH TYPE", [
        ("Play vs Computer (AI)", "ai"),
        ("Human seek - Rated", "seek_rated"),
        ("Human seek - Casual", "seek_casual"),
    ], "Choose opponent / scoring")

def choose_ai_level():
    opts = [("Level %d" % i, i) for i in range(1,9)]
    return menu_screen("AI LEVEL", opts, "Lichess computer strength")

def show_result_screen(white_name, black_name, white_rating, black_rating, result_text, my_result, rated=False):
    fb.fill(BLACK)
    fb.rect(8,8,464,464, CYAN)
    center_text("GAME RESULT", 24, YELLOW)
    center_text(("Rated" if rated else "Casual"), 48, GRAY)
    y = 100
    wr = (" (%s)" % white_rating) if white_rating else ""
    br = (" (%s)" % black_rating) if black_rating else ""
    fb.text(("White: %s%s" % (white_name, wr))[:52], 30, y, WHITE); y+=28
    fb.text(("Black: %s%s" % (black_name, br))[:52], 30, y, WHITE); y+=28
    y += 10
    center_text(result_text[:40], y, GREEN if my_result=='win' else (RED if my_result=='loss' else YELLOW))
    y += 40
    center_text("Touch to continue", y, GRAY)
    d.show()
    wait_tap(timeout_ms=30000)

def draw_wait(msg_text):
    fb.fill_rect(0, 480-0, 0, 0, BLACK)  # noop

def show_scores(white_name, black_name, white_rating, black_rating, rated):
    wr = (" %s" % white_rating) if white_rating else ""
    br = (" %s" % black_rating) if black_rating else ""
    return ("W:%s%s  B:%s%s %s" % (white_name, wr, black_name, br, "(R)" if rated else "(C)"))[:58]

def wait_opponent_move(token, game_id, moves_count, board, user_color, status, info, last_move):
    """Open stream and wait until moves_count increases or game ends. Also allows exit/resign by touch?"""
    # We'll poll the stream; socket timeout allows periodic UI refresh / touch check.
    if socket is None:
        return moves_from_state({}), None
    try:
        addr = socket.getaddrinfo(LICHESS_HOST, 443)[0][-1]
    except Exception as e:
        return None, "DNS/connect error"
    s = socket.socket()
    try:
        try:
            s.settimeout(3)
        except Exception:
            pass
        s.connect(addr)
        s = _wrap_tls(s, LICHESS_HOST)
        req = (
            "GET /api/board/game/stream/%s HTTP/1.1\r\n"
            "Host: %s\r\n"
            "Authorization: Bearer %s\r\n"
            "Accept: application/x-ndjson\r\n"
            "User-Agent: esp32-chess/1.0\r\n"
            "Connection: close\r\n\r\n"
        ) % (game_id, LICHESS_HOST, token)
        s.write(req.encode())
        # read headers
        buf = b""
        while b"\r\n\r\n" not in buf:
            try:
                chunk = s.read(256)
            except Exception:
                chunk = None
            if not chunk:
                # timeout - allow touch check
                chunk = b""
            if chunk == b"":
                # check touch for exit/resign
                p = wait_tap(timeout_ms=50)
                if p:
                    x,y = p
                    if in_rect(x,y,10,440,100,34):
                        resign_game(token, game_id)
                        return None, 'resigned'
                    if in_rect(x,y,380,440,90,34):
                        return None, 'exit'
                    if in_rect(x,y,130,440,100,34):
                        offer_draw(token, game_id)
                    if in_rect(x,y,250,440,110,34):
                        takeback(token, game_id)
                # keep waiting; but we need more data
                # try reading again
                try:
                    chunk2 = s.read(256)
                except Exception:
                    chunk2 = b""
                if not chunk2:
                    continue
                chunk = chunk2
            buf += chunk
            if len(buf) > 4096:
                break
        if b"\r\n\r\n" not in buf:
            return None, "stream error"
        header, rest = buf.split(b"\r\n\r\n", 1)
        first = header.split(b"\r\n", 1)[0]
        if b"200" not in first:
            return None, first.decode('utf-8','ignore')[:60]
        pending = rest
        while True:
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                if all(c in b"0123456789abcdefABCDEF" for c in line) and len(line) < 8:
                    continue
                try:
                    evt = json.loads(line.decode('utf-8'))
                except Exception:
                    continue
                if evt.get('type') == 'gameFull':
                    state = evt.get('state', {})
                    mv = moves_from_state(state)
                    if len(mv) > moves_count or game_status(state) != 'started':
                        return evt, None
                elif evt.get('type') == 'gameState':
                    mv = moves_from_state(evt)
                    if len(mv) > moves_count or game_status(evt) != 'started':
                        return evt, None
                elif evt.get('type') == 'chatLine':
                    pass
            try:
                chunk = s.read(512)
            except Exception:
                chunk = b""
            if not chunk:
                # timeout/no data: check touch
                p = wait_tap(timeout_ms=50)
                if p:
                    x,y = p
                    if in_rect(x,y,10,440,100,34):
                        resign_game(token, game_id)
                        return None, 'resigned'
                    if in_rect(x,y,380,440,90,34):
                        return None, 'exit'
                    if in_rect(x,y,130,440,100,34):
                        offer_draw(token, game_id)
                    if in_rect(x,y,250,440,110,34):
                        takeback(token, game_id)
                continue
            pending += chunk
    finally:
        try:
            s.close()
        except Exception:
            pass

def play_game(token, game_id, my_color, game_info):
    board = parse_fen(START_FEN)
    last_move = None
    selected = None
    moves = []
    state = game_info.get('state', {}) if game_info else {}
    moves = moves_from_state(state)
    # apply moves
    board = parse_fen(START_FEN)
    for mv in moves:
        board = apply_uci_move(board, mv)
    if moves:
        lm = moves[-1]
        last_move = (sq_name_to_idx(lm[0:2]), sq_name_to_idx(lm[2:4]))

    white = game_info.get('white', {}) if game_info else {}
    black = game_info.get('black', {}) if game_info else {}
    rated = game_info.get('rated', False) if game_info else False
    status = show_scores(player_name(white), player_name(black), player_rating(white), player_rating(black), rated)
    info = "You: %s" % my_color

    while True:
        # determine turn
        turn = 'white' if (len(moves) % 2 == 0) else 'black'
        st = game_status(state) if state else 'started'
        my_turn = (turn == my_color) and st == 'started'
        info2 = info + (" | TURN: %s" % turn)
        if st != 'started':
            info2 = info + " | " + st
        draw_board(board, user_color=my_color, selected_idx=selected, last_move=last_move, status=status, info=info2)

        if st != 'started':
            # game over
            w = winner_of(state) if state else None
            if w == my_color:
                my_result = 'win'
                result_text = 'You win! (%s)' % st
            elif w is None:
                my_result = 'draw'
                result_text = 'Draw (%s)' % st
            else:
                my_result = 'loss'
                result_text = 'You lose (%s)' % st
            show_result_screen(player_name(white), player_name(black), player_rating(white), player_rating(black), result_text, my_result, rated)
            return

        if my_turn:
            p = wait_tap(timeout_ms=15000)
            if p is None:
                continue
            x,y = p
            # buttons
            if in_rect(x,y,10,440,100,34):
                resign_game(token, game_id)
                state = {'status':'resign','winner': ('black' if my_color=='white' else 'white')}
                continue
            if in_rect(x,y,130,440,100,34):
                offer_draw(token, game_id)
                status = show_scores(player_name(white), player_name(black), player_rating(white), player_rating(black), rated) + " draw?"
                continue
            if in_rect(x,y,250,440,110,34):
                takeback(token, game_id)
                # refresh by waiting for state
                evt, err = wait_opponent_move(token, game_id, len(moves)-2, board, my_color, status, info2, last_move)
                if evt:
                    if evt.get('type') == 'gameFull':
                        state = evt.get('state', state)
                    else:
                        state = evt
                    moves = moves_from_state(state)
                    board = parse_fen(START_FEN)
                    for mv in moves:
                        board = apply_uci_move(board, mv)
                    last_move = (sq_name_to_idx(moves[-1][0:2]), sq_name_to_idx(moves[-1][2:4])) if moves else None
                    selected = None
                continue
            if in_rect(x,y,380,440,90,34):
                return

            idx = screen_to_board(x,y,my_color)
            if idx is None:
                continue
            piece = board[idx]
            if selected is None:
                # select own piece
                if piece and piece_color(piece) == my_color:
                    selected = idx
                continue
            else:
                if idx == selected:
                    selected = None
                    continue
                # if clicked own piece, switch selection
                if piece and piece_color(piece) == my_color:
                    selected = idx
                    continue
                # attempt move
                uci = idx_to_sq_name(selected) + idx_to_sq_name(idx)
                # auto-promote to queen
                sel_piece = board[selected]
                if sel_piece in ('P','p'):
                    dest_row = idx // 8
                    if (sel_piece == 'P' and dest_row == 0) or (sel_piece == 'p' and dest_row == 7):
                        uci += 'q'
                ok, err = make_move_api(token, game_id, uci)
                if ok:
                    board = apply_uci_move(board, uci)
                    moves.append(uci)
                    last_move = (selected, idx)
                    selected = None
                    # state will be refreshed by opponent wait
                else:
                    # illegal move - show briefly
                    selected = None
                    status2 = status
                    draw_board(board, user_color=my_color, selected_idx=None, last_move=last_move, status=status2, info="Illegal move: %s" % (err or '')[:30])
                    time.sleep_ms(600)
                continue
        else:
            # opponent turn: wait for move
            draw_board(board, user_color=my_color, selected_idx=None, last_move=last_move, status=status, info=info2 + " (waiting)")
            evt, err = wait_opponent_move(token, game_id, len(moves), board, my_color, status, info2, last_move)
            if err == 'exit':
                return
            if err == 'resigned':
                state = {'status':'resign','winner': my_color}
                continue
            if evt is None:
                # timeout/error; retry
                time.sleep_ms(200)
                continue
            if evt.get('type') == 'gameFull':
                state = evt.get('state', state)
                # update names/ratings if present
                white = evt.get('white', white)
                black = evt.get('black', black)
                rated = evt.get('rated', rated)
            else:
                state = evt
            moves = moves_from_state(state)
            board = parse_fen(START_FEN)
            for mv in moves:
                board = apply_uci_move(board, mv)
            if moves:
                lm = moves[-1]
                last_move = (sq_name_to_idx(lm[0:2]), sq_name_to_idx(lm[2:4]))
            status = show_scores(player_name(white), player_name(black), player_rating(white), player_rating(black), rated)

def main():
    try:
        try:
            os.remove('/chess_debug.txt')
        except Exception:
            pass
    except Exception:
        pass
    log('main start')
    gc.collect()
    log('before touch_init')
    touch_init()
    log('after touch_init')
    if not wifi_connected():
        log('wifi not connected')
        msg("CHESS", ["WiFi not connected.", "Connect WiFi from launcher first.", "", "Touch to exit"], RED)
        wait_tap(timeout_ms=10000)
        return

    token = load_token()
    log('token loaded %s' % (len(token) if token else None))
    if not token:
        msg("CHESS", ["No lichess token found.", "Put token in /lichess_token", "or /sd/lichess_token", "", "Touch to exit"], RED)
        wait_tap(timeout_ms=15000)
        return

    acct = None
    last_err = None
    for attempt in range(1, 4):
        log('before get_account')
        ok, res = run_blocking_with_status(
            "LICHESS",
            ["Connecting...", "Fetching account...", "Attempt %d/3" % attempt],
            lambda: get_account(token),
        )
        if ok and res:
            acct = res
            log('after get_account ok')
            break
        last_err = res
        acct = None
        log('after get_account err %s' % last_err)
        msg("LICHESS", ["Connect failed.", str(last_err or 'no response')[:120], "Retrying..."], YELLOW)
        time.sleep_ms(800)
    if not acct:
        msg("LICHESS", ["Could not fetch account.", str(last_err or 'Check token/WiFi.')[:120], "", "Touch to exit"], RED)
        wait_tap(timeout_ms=15000)
        return
    uname = acct.get('username','?')
    log('username %s' % uname)
    # show account
    fb.fill(BLACK)
    center_text("LICHESS", 20, CYAN)
    center_text("User: %s" % uname, 50, WHITE)
    rapid = get_rating(acct, 'rapid')
    blitz = get_rating(acct, 'blitz')
    fb.text("Rapid: %s" % (rapid or '-'), 80, 90, GRAY)
    fb.text("Blitz: %s" % (blitz or '-'), 260, 90, GRAY)
    center_text("Touch to continue", 140, YELLOW)
    d.show()
    wait_tap(timeout_ms=10000)

    side = choose_side()
    log('side=%s' % side)
    if side is None:
        return
    mode = choose_mode()
    log('mode=%s' % str(mode))
    if mode is None:
        return

    ai_level = 3
    rated = False
    if mode == 'ai':
        ai_level = choose_ai_level()
        if ai_level is None:
            return
        rated = False
    elif mode == 'seek_rated':
        rated = True
    else:
        rated = False

    msg("LICHESS", ["Creating game...", "Mode: %s" % mode, "Side: %s" % side], CYAN)

    game = None
    game_id = None
    if mode == 'ai':
        ok, res = run_blocking_with_status(
            "LICHESS",
            ["Creating AI game...", "Level: %s" % ai_level, "Side: %s" % side],
            lambda: create_ai_game(token, level=ai_level, color=side),
        )
        if not ok:
            msg("ERROR", ["Failed to create AI game:", str(res)[:80], "", "Touch to exit"], RED)
            wait_tap(timeout_ms=15000)
            return
        game = res
        game_id = game.get('id') or game.get('game',{}).get('id')
    else:
        # human seek - use board seek and wait for event
        try:
            # start seek (may not return cleanly) and then wait for gameStart
            # use simple POST; some servers return streaming keepAlive
            # We'll do seek request in background-like manner by opening raw socket
            # Simpler: use /api/challenge/open is not board-play; use seek
            msg("LICHESS", ["Creating seek...", "Waiting for opponent...", "(may take a while)"], CYAN)
            # fire seek request (best effort)
            try:
                api_post(token, "/board/seek", data="rated=%s&time=10&increment=0&color=%s" % ('true' if rated else 'false', side))
            except Exception:
                pass
            evt = wait_for_game_start(token, timeout_s=60)
            if evt and evt.get('type') == 'gameStart':
                game_id = evt.get('game',{}).get('id') or evt.get('game',{}).get('gameId')
                game = evt.get('game', {})
        except Exception as e:
            msg("ERROR", ["Seek failed:", str(e)[:80], "", "Touch to exit"], RED)
            wait_tap(timeout_ms=15000)
            return

    if not game_id:
        msg("ERROR", ["No game ID returned.", str(game)[:120], "", "Touch to exit"], RED)
        wait_tap(timeout_ms=15000)
        return

    # fetch game stream to get full state
    msg("LICHESS", ["Game: %s" % game_id, "Loading game state..."], CYAN)
    game_full = None
    try:
        for evt in stream_game_lines(token, game_id):
            if evt.get('type') == 'gameFull':
                game_full = evt
                break
            if evt.get('type') == 'gameState':
                # already started, synthesize
                game_full = {'id': game_id, 'state': evt, 'white': {}, 'black': {}, 'rated': rated}
                break
    except Exception as e:
        msg("ERROR", ["Stream error:", str(e)[:120], "", "Touch to exit"], RED)
        wait_tap(timeout_ms=15000)
        return

    if not game_full:
        msg("ERROR", ["No game state received.", "", "Touch to exit"], RED)
        wait_tap(timeout_ms=15000)
        return

    # determine my color
    white = game_full.get('white', {})
    black = game_full.get('black', {})
    my_color = side if side in ('white','black') else 'white'
    # Try to detect: if white.id/name matches account
    try:
        wid = white.get('id') or white.get('name','')
        bid = black.get('id') or black.get('name','')
        uname_l = uname.lower()
        if str(wid).lower() == uname_l:
            my_color = 'white'
        elif str(bid).lower() == uname_l:
            my_color = 'black'
        elif white.get('aiLevel') and not black.get('aiLevel'):
            # we are black
            my_color = 'black'
        elif black.get('aiLevel') and not white.get('aiLevel'):
            my_color = 'white'
    except Exception:
        pass

    play_game(token, game_id, my_color, game_full)


try:
    main()
except KeyboardInterrupt:
    pass
# Other exceptions propagate to launcher, which shows them on screen.
