"""Periodic table - interactive periodic table"""
# color: #46B4A0
# Periodic table app for Guition ESP32-4848S040C (480x480 ST7701)
# Tap an element to see details. Touch detail screen to go back.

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
GRAY = hw.rgb(140, 140, 140) if hw else 0x8410
DARK = hw.rgb(25, 25, 35) if hw else 0x1082
CYAN = 0x07FF
YELLOW = 0xFFE0

# Category colors (standard-ish periodic table colors)
CAT_COLORS = {
    'a': (hw.rgb(255, 120, 120) if hw else 0xFBEA, "Alkali metal"),
    'e': (hw.rgb(255, 210, 140) if hw else 0xFED0, "Alkaline earth"),
    't': (hw.rgb(255, 180, 180) if hw else 0xFDB6, "Transition metal"),
    'p': (hw.rgb(190, 190, 190) if hw else 0xBDF7, "Post-transition"),
    'm': (hw.rgb(190, 210, 120) if hw else 0xBD98, "Metalloid"),
    'n': (hw.rgb(130, 220, 130) if hw else 0x86EA, "Nonmetal"),
    'h': (hw.rgb(255, 245, 120) if hw else 0xFFF0, "Halogen"),
    'g': (hw.rgb(140, 220, 255) if hw else 0x8E7F, "Noble gas"),
    'l': (hw.rgb(255, 170, 220) if hw else 0xFD5B, "Lanthanide"),
    'c': (hw.rgb(255, 140, 190) if hw else 0xFC73, "Actinide"),
    'u': (hw.rgb(210, 210, 210) if hw else 0xD69A, "Unknown"),
}

# (Z, symbol, name, mass, category, col, row)
# col 1-18, row 1-7 main table, row 9 lanthanides, row 10 actinides
ELEMENTS = [
    (1,"H","Hydrogen","1.008",'n',1,1),
    (2,"He","Helium","4.003",'g',18,1),
    (3,"Li","Lithium","6.94",'a',1,2),
    (4,"Be","Beryllium","9.012",'e',2,2),
    (5,"B","Boron","10.81",'m',13,2),
    (6,"C","Carbon","12.01",'n',14,2),
    (7,"N","Nitrogen","14.01",'n',15,2),
    (8,"O","Oxygen","16.00",'n',16,2),
    (9,"F","Fluorine","19.00",'h',17,2),
    (10,"Ne","Neon","20.18",'g',18,2),
    (11,"Na","Sodium","22.99",'a',1,3),
    (12,"Mg","Magnesium","24.31",'e',2,3),
    (13,"Al","Aluminium","26.98",'p',13,3),
    (14,"Si","Silicon","28.09",'m',14,3),
    (15,"P","Phosphorus","30.97",'n',15,3),
    (16,"S","Sulfur","32.06",'n',16,3),
    (17,"Cl","Chlorine","35.45",'h',17,3),
    (18,"Ar","Argon","39.95",'g',18,3),
    (19,"K","Potassium","39.10",'a',1,4),
    (20,"Ca","Calcium","40.08",'e',2,4),
    (21,"Sc","Scandium","44.96",'t',3,4),
    (22,"Ti","Titanium","47.87",'t',4,4),
    (23,"V","Vanadium","50.94",'t',5,4),
    (24,"Cr","Chromium","52.00",'t',6,4),
    (25,"Mn","Manganese","54.94",'t',7,4),
    (26,"Fe","Iron","55.85",'t',8,4),
    (27,"Co","Cobalt","58.93",'t',9,4),
    (28,"Ni","Nickel","58.69",'t',10,4),
    (29,"Cu","Copper","63.55",'t',11,4),
    (30,"Zn","Zinc","65.38",'t',12,4),
    (31,"Ga","Gallium","69.72",'p',13,4),
    (32,"Ge","Germanium","72.63",'m',14,4),
    (33,"As","Arsenic","74.92",'m',15,4),
    (34,"Se","Selenium","78.97",'n',16,4),
    (35,"Br","Bromine","79.90",'h',17,4),
    (36,"Kr","Krypton","83.80",'g',18,4),
    (37,"Rb","Rubidium","85.47",'a',1,5),
    (38,"Sr","Strontium","87.62",'e',2,5),
    (39,"Y","Yttrium","88.91",'t',3,5),
    (40,"Zr","Zirconium","91.22",'t',4,5),
    (41,"Nb","Niobium","92.91",'t',5,5),
    (42,"Mo","Molybdenum","95.95",'t',6,5),
    (43,"Tc","Technetium","98",'t',7,5),
    (44,"Ru","Ruthenium","101.1",'t',8,5),
    (45,"Rh","Rhodium","102.9",'t',9,5),
    (46,"Pd","Palladium","106.4",'t',10,5),
    (47,"Ag","Silver","107.9",'t',11,5),
    (48,"Cd","Cadmium","112.4",'t',12,5),
    (49,"In","Indium","114.8",'p',13,5),
    (50,"Sn","Tin","118.7",'p',14,5),
    (51,"Sb","Antimony","121.8",'m',15,5),
    (52,"Te","Tellurium","127.6",'m',16,5),
    (53,"I","Iodine","126.9",'h',17,5),
    (54,"Xe","Xenon","131.3",'g',18,5),
    (55,"Cs","Caesium","132.9",'a',1,6),
    (56,"Ba","Barium","137.3",'e',2,6),
    (57,"La","Lanthanum","138.9",'l',3,9),   # shown in lanthanide row
    (58,"Ce","Cerium","140.1",'l',4,9),
    (59,"Pr","Praseodymium","140.9",'l',5,9),
    (60,"Nd","Neodymium","144.2",'l',6,9),
    (61,"Pm","Promethium","145",'l',7,9),
    (62,"Sm","Samarium","150.4",'l',8,9),
    (63,"Eu","Europium","152.0",'l',9,9),
    (64,"Gd","Gadolinium","157.3",'l',10,9),
    (65,"Tb","Terbium","158.9",'l',11,9),
    (66,"Dy","Dysprosium","162.5",'l',12,9),
    (67,"Ho","Holmium","164.9",'l',13,9),
    (68,"Er","Erbium","167.3",'l',14,9),
    (69,"Tm","Thulium","168.9",'l',15,9),
    (70,"Yb","Ytterbium","173.0",'l',16,9),
    (71,"Lu","Lutetium","175.0",'l',17,9),
    (72,"Hf","Hafnium","178.5",'t',4,6),
    (73,"Ta","Tantalum","180.9",'t',5,6),
    (74,"W","Tungsten","183.8",'t',6,6),
    (75,"Re","Rhenium","186.2",'t',7,6),
    (76,"Os","Osmium","190.2",'t',8,6),
    (77,"Ir","Iridium","192.2",'t',9,6),
    (78,"Pt","Platinum","195.1",'t',10,6),
    (79,"Au","Gold","197.0",'t',11,6),
    (80,"Hg","Mercury","200.6",'t',12,6),
    (81,"Tl","Thallium","204.4",'p',13,6),
    (82,"Pb","Lead","207.2",'p',14,6),
    (83,"Bi","Bismuth","209.0",'p',15,6),
    (84,"Po","Polonium","209",'p',16,6),
    (85,"At","Astatine","210",'h',17,6),
    (86,"Rn","Radon","222",'g',18,6),
    (87,"Fr","Francium","223",'a',1,7),
    (88,"Ra","Radium","226",'e',2,7),
    (89,"Ac","Actinium","227",'c',3,10),
    (90,"Th","Thorium","232.0",'c',4,10),
    (91,"Pa","Protactinium","231.0",'c',5,10),
    (92,"U","Uranium","238.0",'c',6,10),
    (93,"Np","Neptunium","237",'c',7,10),
    (94,"Pu","Plutonium","244",'c',8,10),
    (95,"Am","Americium","243",'c',9,10),
    (96,"Cm","Curium","247",'c',10,10),
    (97,"Bk","Berkelium","247",'c',11,10),
    (98,"Cf","Californium","251",'c',12,10),
    (99,"Es","Einsteinium","252",'c',13,10),
    (100,"Fm","Fermium","257",'c',14,10),
    (101,"Md","Mendelevium","258",'c',15,10),
    (102,"No","Nobelium","259",'c',16,10),
    (103,"Lr","Lawrencium","266",'c',17,10),
    (104,"Rf","Rutherfordium","267",'t',4,7),
    (105,"Db","Dubnium","268",'t',5,7),
    (106,"Sg","Seaborgium","269",'t',6,7),
    (107,"Bh","Bohrium","270",'t',7,7),
    (108,"Hs","Hassium","277",'t',8,7),
    (109,"Mt","Meitnerium","278",'u',9,7),
    (110,"Ds","Darmstadtium","281",'u',10,7),
    (111,"Rg","Roentgenium","282",'u',11,7),
    (112,"Cn","Copernicium","285",'u',12,7),
    (113,"Nh","Nihonium","286",'u',13,7),
    (114,"Fl","Flerovium","289",'u',14,7),
    (115,"Mc","Moscovium","290",'u',15,7),
    (116,"Lv","Livermorium","293",'u',16,7),
    (117,"Ts","Tennessine","294",'u',17,7),
    (118,"Og","Oganesson","294",'u',18,7),
]

# Layout
X0 = 4
Y0 = 28
CELL_W = 26
CELL_H = 34
GAP_Y = 10  # gap before lanthanides/actinides


def cell_rect(col, row):
    # row 1-7 main, row 9 lanth, row 10 act
    x = X0 + (col - 1) * CELL_W
    if row <= 7:
        y = Y0 + (row - 1) * CELL_H
    elif row == 9:
        y = Y0 + 7 * CELL_H + GAP_Y
    elif row == 10:
        y = Y0 + 7 * CELL_H + GAP_Y + CELL_H
    else:
        y = Y0 + (row - 1) * CELL_H
    return x, y, CELL_W - 1, CELL_H - 1


def cat_color(cat):
    return CAT_COLORS.get(cat, CAT_COLORS['u'])[0]


def cat_name(cat):
    return CAT_COLORS.get(cat, CAT_COLORS['u'])[1]


def draw_text_center(x, y, w, text, color, bg=None):
    tx = x + max(0, (w - len(text) * 8) // 2)
    if bg is not None:
        fb.fill_rect(x, y, w, 8, bg)
    fb.text(text, tx, y, color)


def draw_table():
    fb.fill(BLACK)
    fb.text("PERIODIC TABLE", 8, 6, WHITE)
    fb.text("Tap element", 360, 6, GRAY)

    # placeholders for La-Lu / Ac-Lr markers in main table
    for (label, col, row, cat) in (("57-71", 3, 6, 'l'), ("89-103", 3, 7, 'c')):
        x, y, w, h = cell_rect(col, row)
        c = cat_color(cat)
        fb.fill_rect(x, y, w, h, c)
        fb.rect(x, y, w, h, BLACK)
        draw_text_center(x, y + 13, w, label, BLACK, c)

    for el in ELEMENTS:
        z, sym, _name, _mass, cat, col, row = el
        x, y, w, h = cell_rect(col, row)
        c = cat_color(cat)
        fb.fill_rect(x, y, w, h, c)
        fb.rect(x, y, w, h, BLACK)
        # atomic number small (top-left, 1px-ish by using text tiny)
        fb.text(str(z), x + 1, y + 2, BLACK)
        # symbol centered
        sx = x + max(0, (w - len(sym) * 8) // 2)
        fb.text(sym, sx, y + 16, BLACK)

    # labels
    y_l = Y0 + 7 * CELL_H + GAP_Y + 2
    fb.text("La-Lu", 4, y_l + 10, GRAY)
    fb.text("Ac-Lr", 4, y_l + 10 + CELL_H, GRAY)

    # exit button
    fb.fill_rect(390, 446, 82, 30, hw.rgb(70, 35, 35) if hw else 0x4824)
    fb.rect(390, 446, 82, 30, WHITE)
    fb.text("EXIT", 414, 457, WHITE)
    d.show()


def element_at(x, y):
    # marker cells
    mx, my, mw, mh = cell_rect(3, 6)
    if mx <= x < mx + mw and my <= y < my + mh:
        return None  # lanthanide range marker
    mx, my, mw, mh = cell_rect(3, 7)
    if mx <= x < mx + mw and my <= y < my + mh:
        return None
    for el in ELEMENTS:
        _z, _sym, _name, _mass, _cat, col, row = el
        ex, ey, ew, eh = cell_rect(col, row)
        if ex <= x < ex + ew and ey <= y < ey + eh:
            return el
    return None


def draw_detail(el):
    z, sym, name, mass, cat, col, row = el
    c = cat_color(cat)
    fb.fill(BLACK)
    # header
    fb.fill_rect(0, 0, 480, 70, DARK)
    fb.text("ELEMENT DETAIL", 10, 10, CYAN)
    fb.text("Touch BACK to return", 10, 30, GRAY)

    # big symbol card
    card_x, card_y, card_w, card_h = 30, 90, 180, 180
    fb.fill_rect(card_x, card_y, card_w, card_h, c)
    fb.rect(card_x, card_y, card_w, card_h, WHITE)
    fb.rect(card_x + 1, card_y + 1, card_w - 2, card_h - 2, WHITE)
    fb.text(str(z), card_x + 10, card_y + 12, BLACK)
    # big symbol using draw_big_text if available
    if hw:
        # center symbol
        sym_scale = 6 if len(sym) <= 2 else 4
        sx = card_x + max(0, (card_w - len(sym) * 8 * sym_scale) // 2)
        sy = card_y + max(20, (card_h - 8 * sym_scale) // 2 - 10)
        hw.draw_big_text(fb, sx, sy, sym, sym_scale, BLACK, c)
    else:
        fb.text(sym, card_x + 70, card_y + 80, BLACK)
    # mass at bottom of card
    ms = str(mass)
    fb.text(ms, card_x + max(0, (card_w - len(ms) * 8) // 2), card_y + card_h - 24, BLACK)

    # info panel
    ix = 240
    iy = 100
    fb.text("Name:", ix, iy, GRAY)
    fb.text(name[:18], ix, iy + 18, WHITE)

    fb.text("Symbol:", ix, iy + 50, GRAY)
    fb.text(sym, ix, iy + 68, WHITE)

    fb.text("Atomic No:", ix, iy + 100, GRAY)
    fb.text(str(z), ix, iy + 118, WHITE)

    fb.text("Atomic Mass:", ix, iy + 150, GRAY)
    fb.text(str(mass), ix, iy + 168, WHITE)

    fb.text("Category:", ix, iy + 200, GRAY)
    fb.text(cat_name(cat)[:18], ix, iy + 218, c)

    fb.text("Period:", ix, iy + 250, GRAY)
    period = row if row <= 7 else (6 if row == 9 else 7)
    fb.text(str(period), ix, iy + 268, WHITE)

    fb.text("Group/Col:", ix + 110, iy + 250, GRAY)
    fb.text(str(col), ix + 110, iy + 268, WHITE)

    # back button
    fb.fill_rect(150, 410, 180, 50, hw.rgb(40, 80, 140) if hw else 0x2490)
    fb.rect(150, 410, 180, 50, WHITE)
    fb.rect(151, 411, 178, 48, WHITE)
    fb.text("BACK", 220, 428, WHITE)
    d.show()


def wait_tap(timeout_ms=None):
    if hw:
        return hw.touch_wait(timeout_ms=timeout_ms)
    return None


def main():
    if hw:
        try:
            hw.touch_init()
        except Exception:
            pass

    draw_table()
    while True:
        p = wait_tap(timeout_ms=30000)
        if p is None:
            continue
        x, y = p
        # exit button
        if 390 <= x <= 472 and 446 <= y <= 476:
            try:
                fb.fill(BLACK)
                d.show()
            except Exception:
                pass
            return

        el = element_at(x, y)
        if el is None:
            continue

        # show detail
        draw_detail(el)
        while True:
            p2 = wait_tap(timeout_ms=30000)
            if p2 is None:
                continue
            x2, y2 = p2
            if 150 <= x2 <= 330 and 410 <= y2 <= 460:
                break
            # also allow tap anywhere on bottom area as back convenience
            if y2 > 400:
                break
        draw_table()


try:
    main()
except Exception as e:
    try:
        fb.fill(BLACK)
        fb.text("Periodic table error:", 10, 10, 0xF800)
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
