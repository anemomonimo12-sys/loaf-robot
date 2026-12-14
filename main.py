#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted robot's first sourdough.

Draws one 1024x1024 picture with a tiny scanline rasterizer (stdlib only,
no network, fully deterministic) and writes it to /output/entry.png.
The scene is rendered at 2x and box-downsampled for smooth edges.
"""

import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = H = 1024 * S
buf = bytearray(W * H * 3)


def C(hexs):
    return bytes((int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16)))


def blend_span(y, x0, x1, col, alpha):
    """Fill row y, x in [x0, x1) with col at alpha 0..1."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0
    if alpha >= 0.999:
        buf[i:i + n * 3] = col * n
    elif alpha > 0.003:
        r, g, b = col
        ia = 1.0 - alpha
        for k in range(i, i + n * 3, 3):
            buf[k] = int(buf[k] * ia + r * alpha)
            buf[k + 1] = int(buf[k + 1] * ia + g * alpha)
            buf[k + 2] = int(buf[k + 2] * ia + b * alpha)


def poly(pts, col, alpha=1.0):
    """Scanline polygon fill. pts in 1024-space."""
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
    n = len(p)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            ax, ay = p[i]
            bx, by = p[(i + 1) % n]
            if (ay <= yc < by) or (by <= yc < ay):
                xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            blend_span(y, int(xs[i] + 0.5), int(xs[i + 1] + 0.5), col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=1.0, rot=0.0, a0=0.0, a1=360.0):
    steps = max(24, int(max(rx, ry) / 3))
    pts = []
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    for i in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * i / steps)
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    if a1 - a0 < 360:
        pts.append((cx, cy))
    poly(pts, col, alpha)


def rrect(cx, cy, w, h, r, col, alpha=1.0, rot=0.0):
    pts = []
    for (ox, oy, start) in ((w/2-r, -h/2+r, -90), (w/2-r, h/2-r, 0),
                            (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180)):
        for i in range(9):
            t = math.radians(start + 90 * i / 8)
            pts.append((ox + r * math.cos(t), oy + r * math.sin(t)))
    if rot:
        cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        pts = [(cx + x * cr - y * sr, cy + x * sr + y * cr) for x, y in pts]
    else:
        pts = [(cx + x, cy + y) for x, y in pts]
    poly(pts, col, alpha)


def capsule(x0, y0, x1, y1, w, col, alpha=1.0):
    """Thick line with round caps, as a polygon."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    pts = []
    base = math.atan2(dy, dx)
    for i in range(13):                      # cap at end
        t = base - math.pi / 2 + math.pi * i / 12
        pts.append((x1 + w / 2 * math.cos(t), y1 + w / 2 * math.sin(t)))
    for i in range(13):                      # cap at start
        t = base + math.pi / 2 + math.pi * i / 12
        pts.append((x0 + w / 2 * math.cos(t), y0 + w / 2 * math.sin(t)))
    poly(pts, col, alpha)


def stroke(pts, w, col, alpha=1.0):
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col, alpha)


def arc(cx, cy, r, a0, a1, w, col, alpha=1.0, ry=None):
    ry = r if ry is None else ry
    steps = max(12, int(abs(a1 - a0) / 6))
    pts = [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
            cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
           for i in range(steps + 1)]
    stroke(pts, w, col, alpha)


def bez(p0, p1, p2, p3, w, col, alpha=1.0):
    pts = []
    for i in range(25):
        t = i / 24
        u = 1 - t
        pts.append((u**3*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0],
                    u**3*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]))
    stroke(pts, w, col, alpha)


def soft_ellipse(cx, cy, rx, ry, col, alpha):
    for i in range(6, 0, -1):
        f = i / 6
        ellipse(cx, cy, rx * f, ry * f, col, alpha / 3.2)


# ---------------------------------------------------------------- scene
def background():
    top, bot = C("#f9e3b8"), C("#f3c98d")
    for y in range(H):
        t = (y // (8 * S)) * 8 / 1024
        col = bytes(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
        buf[y * W * 3:(y + 1) * W * 3] = col * W
    # warm glow behind the hero
    soft_ellipse(512, 470, 430, 430, C("#fff3d0"), 0.55)
    # arched window, left
    rrect(185, 300, 210, 360, 100, C("#8a5a34"))
    rrect(185, 300, 186, 336, 88, C("#ffe9b0"))
    rrect(185, 330, 186, 270, 60, C("#ffd98a"))
    ellipse(140, 215, 42, 42, C("#fff7d6"))
    soft_ellipse(140, 215, 80, 80, C("#fff2c0"), 0.5)
    capsule(185, 140, 185, 465, 10, C("#8a5a34"))
    capsule(95, 305, 275, 305, 10, C("#8a5a34"))
    ellipse(120, 420, 70, 34, C("#e8a86b"))          # rooftops outside
    ellipse(255, 435, 80, 40, C("#dd9957"))
    poly([(78, 150), (130, 150), (112, 470), (78, 470)], C("#c65f4e"))   # curtains
    poly([(292, 150), (240, 150), (258, 470), (292, 470)], C("#c65f4e"))
    # shelf with jars, right
    rrect(868, 352, 218, 18, 8, C("#8a5a34"))
    for (x, w, h, col) in ((800, 48, 76, "#e8f0e2"), (862, 42, 60, "#f6e3c2"),
                           (922, 52, 88, "#e2ecf2")):
        rrect(x, 343 - h / 2, w, h, 12, C(col))
        rrect(x, 343 - h - 6, w * 0.7, 14, 6, C("#a06a3c"))
        ellipse(x, 343 - h / 2 + 12, w * 0.32, h * 0.3, C("#d9b078"), 0.8)
    # hanging pan + whisk silhouettes
    capsule(800, 420, 800, 458, 8, C("#7a4e2c"))
    ellipse(800, 498, 42, 42, C("#5d6a72"))
    ellipse(800, 498, 32, 32, C("#76858f"))
    capsule(930, 420, 930, 466, 8, C("#7a4e2c"))
    ellipse(930, 504, 28, 40, C("#98a5ad"))
    # string lights across the top
    for i in range(41):
        x = 30 + i * 24.1
        y = 42 + 34 * math.sin(i / 40 * math.pi * 3) ** 2
        if i % 2 == 0:
            soft_ellipse(x, y + 14, 17, 17, C("#ffdf8e"), 0.8)
            ellipse(x, y + 14, 7, 9, C("#ffe9a8"))
    pts = [(30 + i * 24.1, 42 + 34 * math.sin(i / 40 * math.pi * 3) ** 2)
           for i in range(41)]
    stroke(pts, 3, C("#9a6a40"), 0.7)
    # counter
    poly([(0, 868), (1024, 868), (1024, 1024), (0, 1024)], C("#a06a3c"))
    poly([(0, 868), (1024, 868), (1024, 892), (0, 892)], C("#bc8148"))
    for x in range(60, 1024, 150):
        capsule(x, 900, x - 26, 1018, 5, C("#8a5a34"), 0.55)
    soft_ellipse(512, 884, 300, 30, C("#6e4525"), 0.5)   # hero shadow


def flour_puffs():
    for (x, y, r, a) in ((300, 330, 46, .5), (724, 318, 52, .5),
                         (262, 520, 38, .4), (762, 540, 42, .4),
                         (360, 250, 30, .45), (668, 238, 34, .45)):
        soft_ellipse(x, y, r, r * 0.78, C("#ffffff"), a)
    # deterministic dust speckles
    seed = 1234567
    for _ in range(260):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = 190 + seed % 650
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = 130 + seed % 700
        r = 1.6 + (seed % 30) / 12
        ellipse(x, y, r, r, C("#ffffff"), 0.5)


def robot():
    mint, mint_d = C("#a8d8c4"), C("#7fb8a2")
    cream = C("#fdf6e3")
    # legs + feet (standing proudly on tiptoe)
    capsule(452, 828, 446, 872, 34, mint_d)
    capsule(572, 828, 584, 868, 34, mint_d)
    ellipse(438, 880, 46, 17, C("#e07856"))
    ellipse(596, 876, 46, 17, C("#e07856"))
    # torso
    rrect(512, 722, 308, 268, 92, mint)
    rrect(512, 722, 308, 268, 92, C("#000000"), 0.0)
    ellipse(512, 640, 140, 60, C("#c4e8d6"), 0.8)       # chest sheen
    # apron
    poly([(420, 648), (604, 648), (636, 846), (388, 846)], cream)
    poly([(420, 648), (604, 648), (612, 700), (412, 700)], C("#f3e6c8"))
    capsule(452, 648, 470, 606, 16, cream)              # apron straps
    capsule(572, 648, 554, 606, 16, cream)
    rrect(512, 788, 118, 74, 18, C("#f7ecd2"))          # pocket
    stroke([(460, 760), (564, 760)], 6, C("#e3d0a8"))
    # heart patch on the pocket
    ellipse(496, 786, 15, 15, C("#e07856"))
    ellipse(528, 786, 15, 15, C("#e07856"))
    poly([(482, 792), (542, 792), (512, 832)], C("#e07856"))
    # flour handprint on the apron
    ellipse(448, 722, 20, 24, C("#ffffff"), 0.85)
    for dx in (-18, -6, 6, 18):
        ellipse(448 + dx, 692 - abs(dx) // 3, 6, 13, C("#ffffff"), 0.85)
    ellipse(592, 736, 26, 16, C("#ffffff"), 0.6)        # flour smears
    ellipse(430, 812, 34, 14, C("#ffffff"), 0.55)
    # arms raised, hoisting the board
    for side in (-1, 1):
        sx, ex, hx = 512 + side * 138, 512 + side * 238, 512 + side * 196
        capsule(sx, 664, ex, 486, 46, mint)
        capsule(ex, 486, hx, 302, 40, mint)
        ellipse(ex, 486, 30, 30, mint_d)                # elbow joint
        ellipse(ex, 486, 13, 13, C("#5d8a76"))
        ellipse(sx, 664, 36, 36, mint_d)                # shoulder
        ellipse(hx, 292, 30, 24, cream)                 # mitten hand
        for f in (-16, 0, 16):
            ellipse(hx + f, 272, 9, 15, cream)          # fingers gripping
        ellipse(hx, 300, 26, 12, C("#ffffff"), 0.7)     # flour on hands
    # neck + head
    rrect(512, 592, 84, 44, 16, mint_d)
    rrect(512, 452, 352, 304, 118, mint)
    ellipse(512, 330, 150, 42, C("#c4e8d6"), 0.85)      # head sheen
    ellipse(330, 462, 24, 46, mint_d)                   # ear caps
    ellipse(694, 462, 24, 46, mint_d)
    ellipse(330, 462, 11, 26, C("#e8b04e"))
    ellipse(694, 462, 11, 26, C("#e8b04e"))
    # face screen
    rrect(512, 462, 282, 224, 92, C("#173f3a"))
    ellipse(452, 392, 96, 40, C("#2a5a52"), 0.8)        # screen sheen
    # left eye: big, glowing, hopeful (looking up at the loaf)
    soft_ellipse(448, 446, 52, 52, C("#ffd166"), 0.85)
    ellipse(448, 446, 30, 36, C("#ffd166"))
    ellipse(448, 440, 17, 22, C("#fff3c4"))
    ellipse(438, 428, 8, 10, C("#ffffff"))
    # right eye: squinting shut with pride, a happy arc
    arc(578, 452, 34, 195, 345, 13, C("#ffd166"), ry=30)
    # raised proud brow over the glowing eye
    arc(448, 414, 36, 205, 320, 9, C("#ffd166"), ry=26)
    # open delighted mouth
    ellipse(512, 528, 34, 27, C("#0d2b27"))
    ellipse(512, 540, 24, 14, C("#e07856"))             # tongue
    arc(512, 520, 36, 15, 165, 7, C("#ffd166"), ry=28)
    # rosy cheeks, one dusted white
    soft_ellipse(404, 512, 30, 20, C("#f2a18c"), 0.9)
    soft_ellipse(622, 512, 30, 20, C("#f2a18c"), 0.9)
    ellipse(646, 492, 20, 13, C("#ffffff"), 0.5)       # flour on cheek
    ellipse(386, 382, 26, 15, C("#ffffff"), 0.45)       # flour on forehead
    ellipse(618, 340, 44, 20, C("#ffffff"), 0.65)        # flour cap on head
    ellipse(428, 338, 34, 18, C("#ffffff"), 0.6)
    # tiny chef hat, knocked sideways by the battle
    ellipse(316, 398, 54, 38, cream, rot=-28)
    ellipse(284, 374, 38, 30, cream)
    ellipse(344, 368, 36, 28, cream)
    rrect(326, 422, 100, 28, 14, C("#f3e6c8"), rot=-28)
    ellipse(300, 380, 28, 15, C("#ffffff"), 0.8)


def loaf_and_board():
    # steam curls
    for (x, ph) in ((420, 0), (540, 2), (650, 4)):
        pts = [(x + 16 * math.sin(ph + i / 3.2), 118 - i * 11) for i in range(9)]
        stroke(pts, 9, C("#ffffff"), 0.55)
    # the lopsided loaf: grand on the left, sagging off the right edge
    crust, crust_l, crust_d = C("#c47b33"), C("#e2a452"), C("#9c5a24")
    ellipse(688, 238, 92, 78, crust_d)                  # drooping lobe
    ellipse(688, 226, 92, 78, crust)
    ellipse(462, 196, 218, 96, crust_d, rot=-5)         # main body shadow side
    ellipse(458, 182, 218, 96, crust, rot=-5)
    ellipse(430, 152, 168, 62, crust_l, rot=-7)         # golden top
    ellipse(300, 214, 74, 52, crust, rot=8)             # small left sag
    ellipse(706, 262, 62, 40, crust_l, rot=18)          # droop highlight
    ellipse(742, 292, 34, 46, crust, rot=14)             # sagging tip
    ellipse(748, 318, 20, 26, crust_l, rot=14)
    ellipse(770, 372, 9, 13, crust_l)                    # falling crumb
    ellipse(796, 416, 7, 10, crust_l)
    # flour dusting on top
    ellipse(408, 132, 92, 22, C("#fdf3dc"), 0.75, rot=-7)
    ellipse(540, 146, 56, 16, C("#fdf3dc"), 0.65, rot=-4)
    ellipse(660, 176, 44, 18, C("#fdf3dc"), 0.75, rot=10)
    # scored slashes opening pale
    for (x, y, r) in ((352, 158, -18), (452, 140, -14), (548, 150, -8)):
        ellipse(x, y, 40, 10, C("#f3d9a4"), rot=r)
        ellipse(x, y + 4, 40, 6, C("#dfb877"), rot=r)
    ellipse(688, 214, 34, 11, C("#f7e3b8"), rot=24)     # slash on the droop
    # wooden board, tilted under the weight
    rrect(512, 282, 596, 38, 19, C("#8a5a34"), rot=-3)
    rrect(512, 274, 596, 30, 15, C("#b07a44"), rot=-3)
    for (x0, y0, x1, y1) in ((300, 268, 470, 259), (560, 256, 730, 247)):
        capsule(x0, y0, x1, y1, 5, C("#8a5a34"), 0.6)
    ellipse(238, 292, 17, 17, C("#8a5a34"))             # board handle hole end
    ellipse(238, 292, 8, 8, C("#6e4525"))
    for hx in (316, 708):                                # fingers over the board
        for f in (-17, 0, 17):
            ellipse(hx + f, 288, 10, 17, C("#fdf6e3"))
        ellipse(hx, 300, 27, 11, C("#ffffff"), 0.65)


def props():
    # tipped flour bag, left, spilling its guts
    ellipse(168, 886, 118, 26, C("#ffffff"), 0.9)       # spill
    ellipse(240, 878, 70, 20, C("#ffffff"), 0.85)
    rrect(150, 812, 128, 150, 26, C("#e8dcc0"), rot=14)
    rrect(150, 812, 128, 150, 26, C("#000000"), 0.0)
    poly([(96, 752), (206, 726), (218, 772), (108, 798)], C("#d9c8a4"))
    ellipse(150, 822, 42, 42, C("#fdf6e3"))
    for i in range(3):                                   # wheat mark
        ellipse(138, 840 - i * 14, 6, 13, C("#d99a35"), rot=-38)
        ellipse(162, 840 - i * 14, 6, 13, C("#d99a35"), rot=38)
    capsule(150, 852, 150, 806, 6, C("#b07a44"))
    ellipse(196, 770, 40, 26, C("#ffffff"), 0.9)         # flour bursting out
    ellipse(228, 792, 30, 20, C("#ffffff"), 0.85)
    # mixing bowl + spoon, right
    ellipse(852, 884, 104, 24, C("#ffffff"), 0.55)
    poly([(762, 812), (942, 812), (912, 884), (792, 884)], C("#c65f4e"))
    ellipse(852, 812, 90, 20, C("#a84a3c"))
    ellipse(852, 808, 78, 16, C("#f7e3b8"))              # dough inside
    capsule(896, 806, 946, 726, 15, C("#b07a44"))        # spoon
    ellipse(952, 714, 17, 24, C("#c98d54"), rot=32)
    ellipse(852, 852, 60, 12, C("#e07856"), 0.7)
    ellipse(700, 852, 21, 27, C("#fdf6e3"))
    ellipse(742, 858, 21, 27, C("#f7e3b8"))
    # flour footprints marching to the counter edge
    for (x, y, r) in ((386, 916, -18), (440, 938, 14), (606, 922, 18),
                      (656, 944, -12)):
        ellipse(x, y, 15, 24, C("#ffffff"), 0.5, rot=r)


FONT = {
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def sign():
    rrect(512, 958, 648, 92, 20, C("#6e4525"))
    rrect(512, 958, 624, 70, 14, C("#8a5a34"))
    text = "LOAF ACHIEVED!"
    cell = 6
    w = len(text) * 6 * cell - cell
    x = 512 - w / 2
    y = 958 - 7 * cell / 2
    for ch in text:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "1":
                    rrect(x + col * cell + cell / 2, y + row * cell + cell / 2,
                          cell * 0.92, cell * 0.92, 2, C("#fdf6e3"))
        x += 6 * cell
    ellipse(224, 958, 9, 9, C("#e8b04e"))
    ellipse(800, 958, 9, 9, C("#e8b04e"))


def downsample():
    out = bytearray(1024 * 1024 * 3)
    row = W * 3
    for y in range(1024):
        a = (2 * y) * row
        b = a + row
        o = y * 1024 * 3
        for x in range(1024):
            i = a + x * 6
            j = b + x * 6
            out[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2
            out[o + 1] = (buf[i+1] + buf[i+4] + buf[j+1] + buf[j+4] + 2) >> 2
            out[o + 2] = (buf[i+2] + buf[i+5] + buf[j+2] + buf[j+5] + 2) >> 2
            o += 3
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    background()
    flour_puffs()
    robot()
    loaf_and_board()
    props()
    sign()
    pixels = downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", pixels)
    except OSError:
        os.makedirs("output", exist_ok=True)
        write_png(os.path.join("output", "entry.png"), pixels)


if __name__ == "__main__":
    main()
