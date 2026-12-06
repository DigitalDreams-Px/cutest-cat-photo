#!/usr/bin/env python3
"""Cutest Cat Photo Contest — program-generated kitten portrait.

Pure Python stdlib. Draws an adorable orange tabby kitten portrait
(2x supersampled, then downsampled for smooth edges) and writes it to
/output/entry.png. Fully deterministic: no randomness, no time, no I/O
besides the output file, so two runs produce byte-identical output.

Gate: PNG, <= 1 MiB, <= 1024x1024. Output is 1024x1024.
"""

import binascii
import hashlib
import os
import struct
import zlib

OUT = "/output/entry.png"
W = H = 1024          # output size
SS = 2                # supersample factor
IW = W * SS           # internal buffer size

# ---------------------------------------------------------------- PNG encode
def _chunk(typ, data):
    c = struct.pack(">I", len(data)) + typ + data
    c += struct.pack(">I", binascii.crc32(typ + data) & 0xFFFFFFFF)
    return c

def write_png(path, w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb[y * w * 3:(y + 1) * w * 3])
                   for y in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
           + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

# ---------------------------------------------------------------- canvas
buf = bytearray(IW * IW * 3)

def _idx(x, y):
    return (y * IW + x) * 3

def blend(x, y, r, g, b, a=1.0):
    """Blend a colour over pixel (x, y) in internal coords."""
    if x < 0 or y < 0 or x >= IW or y >= IW or a <= 0:
        return
    i = _idx(x, y)
    if a >= 1.0:
        buf[i] = r
        buf[i + 1] = g
        buf[i + 2] = b
    else:
        buf[i] = int(r * a + buf[i] * (1 - a))
        buf[i + 1] = int(g * a + buf[i + 1] * (1 - a))
        buf[i + 2] = int(b * a + buf[i + 2] * (1 - a))

def _s(v):
    return int(round(v * SS))

def disc(cx, cy, rad, color, a=1.0):
    """Filled circle, coords in output space."""
    cx, cy, rad = _s(cx), _s(cy), _s(rad)
    r2 = rad * rad
    for y in range(max(0, cy - rad), min(IW, cy + rad + 1)):
        dy = y - cy
        dx = int((r2 - dy * dy) ** 0.5)
        for x in range(max(0, cx - dx), min(IW, cx + dx + 1)):
            blend(x, y, *color, a)

def ellipse(cx, cy, rx, ry, color, a=1.0):
    cx, cy, rx, ry = _s(cx), _s(cy), _s(rx), _s(ry)
    for y in range(max(0, cy - ry), min(IW, cy + ry + 1)):
        dy = (y - cy) / ry
        dx = int(rx * (1 - dy * dy) ** 0.5)
        for x in range(max(0, cx - dx), min(IW, cx + dx + 1)):
            blend(x, y, *color, a)

def poly(points, color, a=1.0):
    """Filled polygon, points in output space."""
    pts = [(_s(x), _s(y)) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(max(0, min(ys)), min(IW, max(ys) + 1)):
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            for x in range(max(0, int(xs[i])), min(IW, int(xs[i + 1]) + 1)):
                blend(x, y, *color, a)

def thick_line(x0, y0, x1, y1, width, color, a=1.0):
    """Line with round caps, coords in output space."""
    x0, y0, x1, y1 = _s(x0), _s(y0), _s(x1), _s(y1)
    steps = int(max(abs(x1 - x0), abs(y1 - y0), 1)) + 1
    rad = max(1, _s(width) / 2)
    r2 = rad * rad
    for s in range(steps + 1):
        t = s / steps
        cx = int(x0 + (x1 - x0) * t)
        cy = int(y0 + (y1 - y0) * t)
        ri = int(rad)
        for y in range(cy - ri, cy + ri + 1):
            dy = y - cy
            dx = int((r2 - dy * dy) ** 0.5) if r2 - dy * dy > 0 else 0
            for x in range(cx - dx, cx + dx + 1):
                blend(x, y, *color, a)

def arc(cx, cy, rx, ry, a0, a1, width, color, a=1.0):
    """Elliptical arc (angles in degrees), coords in output space."""
    import math
    steps = 60
    prev = None
    for s in range(steps + 1):
        ang = math.radians(a0 + (a1 - a0) * s / steps)
        x = cx + rx * math.cos(ang)
        y = cy + ry * math.sin(ang)
        if prev is not None:
            thick_line(prev[0], prev[1], x, y, width, color, a)
        prev = (x, y)

def rounded_rect(x0, y0, x1, y1, r, color, a=1.0):
    poly([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
          (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)], color, a)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        disc(cx, cy, r, color, a)

def heart(cx, cy, size, color, a=1.0):
    """Small heart, coords in output space."""
    import math
    pts = []
    for t in range(0, 101):
        th = 2 * math.pi * t / 100
        x = 16 * math.sin(th) ** 3
        y = (13 * math.cos(th) - 5 * math.cos(2 * th)
             - 2 * math.cos(3 * th) - math.cos(4 * th))
        pts.append((cx + x * size / 16, cy - y * size / 16))
    poly(pts, color, a)

# tiny 5x7 bitmap font (only the letters the name tag needs)
FONT_5X7 = {
    "M": ("X...X", "XX.XX", "X.X.X", "X.X.X", "X...X", "X...X", "X...X"),
    "I": ("XXXXX", "..X..", "..X..", "..X..", "..X..", "..X..", "XXXXX"),
    "L": ("X....", "X....", "X....", "X....", "X....", "X....", "XXXXX"),
    "O": (".XXX.", "X...X", "X...X", "X...X", "X...X", "X...X", ".XXX."),
}

def draw_text(text, cx, cy, scale, color):
    """Draw text centred on (cx, cy), coords in output space."""
    cell = 6 * scale
    total = len(text) * cell - scale
    x = cx - total // 2
    top = cy - (7 * scale) // 2
    for ch in text:
        glyph = FONT_5X7[ch]
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == "X":
                    poly([(x + col * scale, top + row * scale),
                          (x + (col + 1) * scale, top + row * scale),
                          (x + (col + 1) * scale, top + (row + 1) * scale),
                          (x + col * scale, top + (row + 1) * scale)],
                         color)
        x += cell

# ---------------------------------------------------------------- colours
CREAM_TOP = (255, 246, 232)
CREAM_BOT = (255, 221, 187)
ORANGE = (247, 168, 89)
ORANGE_DK = (224, 138, 60)
ORANGE_LT = (252, 196, 128)
CREAM_FUR = (255, 233, 201)
PINK_EAR = (249, 168, 184)
PINK_NOSE = (239, 126, 147)
PINK_TONGUE = (244, 154, 175)
IRIS = (214, 123, 41)
IRIS_RIM = (138, 75, 18)
PUPIL = (30, 18, 8)
WHITE = (255, 255, 255)
BROWN = (94, 58, 32)
BLUSH = (247, 168, 160)
BOW = (232, 106, 138)
BOW_DK = (205, 74, 108)
BLANKET = (191, 224, 207)
BLANKET_DK = (143, 199, 171)

# ---------------------------------------------------------------- background
def background():
    for y in range(IW):
        t = y / IW
        r = int(CREAM_TOP[0] + (CREAM_BOT[0] - CREAM_TOP[0]) * t)
        g = int(CREAM_TOP[1] + (CREAM_BOT[1] - CREAM_TOP[1]) * t)
        b = int(CREAM_TOP[2] + (CREAM_BOT[2] - CREAM_TOP[2]) * t)
        i = y * IW * 3
        buf[i:i + IW * 3] = bytes((r, g, b)) * IW
    # soft bokeh dots
    for cx, cy, rad, a in ((150, 150, 46, 0.10), (880, 120, 60, 0.08),
                           (920, 830, 52, 0.08), (110, 850, 40, 0.10),
                           (500, 90, 34, 0.08), (60, 480, 30, 0.07),
                           (970, 470, 36, 0.07)):
        disc(cx, cy, rad, (255, 255, 255), a)
    # faint corner hearts
    heart(120, 130, 26, (244, 154, 175), 0.35)
    heart(905, 150, 20, (244, 154, 175), 0.30)
    heart(895, 880, 24, (244, 154, 175), 0.28)
    heart(130, 890, 18, (244, 154, 175), 0.28)

# ---------------------------------------------------------------- kitten
def ear(cx, cy, tip_x, tip_y, tilt):
    """One ear: outer triangle + pink inner triangle."""
    base_l = (cx - 95, cy + 55)
    base_r = (cx + 95, cy + 55)
    tip = (tip_x, tip_y)
    poly([base_l, tip, base_r], ORANGE)
    # inner ear, slightly inset toward the tip
    ix = (base_l[0] + tip[0]) / 2
    iy = (base_l[1] + tip[1]) / 2
    jx = (base_r[0] + tip[0]) / 2
    jy = (base_r[1] + tip[1]) / 2
    poly([(ix, iy + 18), (tip[0], tip[1] + 52),
          (jx, jy + 18)], PINK_EAR)
    # ear fluff tuft at the base
    disc(cx, cy + 62, 34, ORANGE)

def eye(cx, cy):
    # white rim / outline
    ellipse(cx, cy, 86, 96, (255, 255, 255))
    ellipse(cx, cy, 80, 90, IRIS_RIM)
    ellipse(cx, cy, 72, 82, IRIS)
    # iris shading: darker top crescent
    ellipse(cx, cy - 26, 72, 56, (176, 92, 26), 0.42)
    # vertical slit pupil
    ellipse(cx, cy, 20, 52, PUPIL)
    # highlights: big upper-left, small lower-right
    disc(cx - 26, cy - 32, 22, WHITE)
    disc(cx + 24, cy + 30, 10, WHITE, 0.9)

def kitten():
    # ears (behind head)
    ear(330, 330, 250, 128, -1)
    ear(694, 330, 774, 128, 1)
    # head
    ellipse(512, 520, 330, 300, ORANGE)
    # cheek fluff scallops along the lower head
    for cx, cy, rad in ((250, 690, 62), (330, 760, 70), (430, 800, 66),
                        (540, 806, 66), (640, 790, 66), (730, 740, 64),
                        (790, 680, 56)):
        disc(cx, cy, rad, ORANGE)
    # forehead tabby stripes
    for x0, y0, x1, y1 in ((430, 300, 448, 356), (512, 288, 512, 348),
                           (594, 300, 576, 356)):
        thick_line(x0, y0, x1, y1, 13, ORANGE_DK, 0.85)
    # cheek stripes
    thick_line(262, 640, 318, 668, 10, ORANGE_DK, 0.6)
    thick_line(762, 640, 706, 668, 10, ORANGE_DK, 0.6)
    # muzzle: cream patch
    ellipse(512, 668, 150, 108, CREAM_FUR)
    # blush
    ellipse(330, 640, 52, 30, BLUSH, 0.55)
    ellipse(694, 640, 52, 30, BLUSH, 0.55)
    # eyes
    eye(392, 500)
    eye(632, 500)
    # happy raised brow arcs
    arc(392, 396, 62, 26, 200, 340, 9, ORANGE_DK, 0.7)
    arc(632, 396, 62, 26, 200, 340, 9, ORANGE_DK, 0.7)
    # nose: rounded triangle
    poly([(482, 612), (542, 612), (512, 648)], PINK_NOSE)
    disc(497, 616, 12, (255, 255, 255), 0.5)
    # mouth: little cat "w"
    arc(482, 646, 30, 24, 10, 170, 8, BROWN)
    arc(542, 646, 30, 24, 10, 170, 8, BROWN)
    # tiny tongue peeking out
    ellipse(512, 692, 22, 26, PINK_TONGUE)
    thick_line(512, 676, 512, 700, 5, (214, 110, 130), 0.8)
    # whiskers
    for y, dy in ((600, -26), (640, 0), (680, 26)):
        thick_line(196, y, 330, y + dy, 4, BROWN, 0.75)
        thick_line(828, y, 694, y + dy, 4, BROWN, 0.75)
    # pink bow sitting on the right ear
    bx, by = 742, 232
    poly([(bx, by), (bx - 54, by - 30), (bx - 54, by + 30)], BOW)
    poly([(bx, by), (bx + 54, by - 30), (bx + 54, by + 30)], BOW)
    disc(bx, by, 18, BOW_DK)
    disc(bx, by, 11, BOW)
    # tiny sparkle beside the bow
    thick_line(838, 176, 838, 204, 4, (255, 255, 255), 0.9)
    thick_line(824, 190, 852, 190, 4, (255, 255, 255), 0.9)

def blanket_and_paws():
    # soft blanket band the kitten peeks over
    rounded_rect(0, 920, 1024, 1024, 40, BLANKET)
    # stitching dashes
    for x in range(30, 1024, 46):
        thick_line(x, 946, x + 24, 946, 5, BLANKET_DK, 0.8)
    # two little paws resting on the blanket
    for cx in (400, 624):
        ellipse(cx, 918, 74, 46, ORANGE)
        ellipse(cx, 900, 62, 30, CREAM_FUR)
        for dx in (-26, 0, 26):
            thick_line(cx + dx, 906, cx + dx, 930, 5, ORANGE_DK, 0.7)
    # name tag: Milo, with a heart on each side of the blanket
    heart(150, 972, 16, (232, 106, 138), 0.85)
    heart(874, 972, 16, (232, 106, 138), 0.85)
    rounded_rect(448, 966, 576, 1006, 16, CREAM_FUR)
    draw_text("MILO", 512, 986, 4, BROWN)

# ---------------------------------------------------------------- main
def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            for c in range(3):
                s = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * IW + x * SS) * 3 + c
                    s += buf[base] + buf[base + 3]
                out[(y * W + x) * 3 + c] = s // (SS * SS)
    return out

def main():
    background()
    kitten()
    blanket_and_paws()
    rgb = downsample()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    size = write_png(OUT, W, H, rgb)
    sha = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
    print(f"wrote {OUT}: {W}x{H}, {size} bytes, sha256 {sha}")

if __name__ == "__main__":
    main()
