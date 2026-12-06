#!/usr/bin/env python3
"""The World in One Day: a broadsheet front page for one UTC day of world news.

The page is drawn from news_data.json, found next to this file (or at the path
given as the only argument), and written as a 1024 x 1024 PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (default /output) and to entry.png beside this
file. Drawing reads no clock, network or randomness, so the same data always
gives the same bytes. Where Pillow or a font is missing, the committed
entry.png is written out unchanged.
"""
from __future__ import annotations

import io
import json
import math
import os
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # a bare Python install has no Pillow
    Image = ImageDraw = ImageFont = None

ROOT = Path(__file__).resolve().parent
SIZE = 1024      # canvas edge, in page pixels
SS = 3           # the page is drawn at SS x and reduced once, which anti-aliases every edge
MARGIN = 18.0
TOP = 12.0
GUTTER = 14.0
INNER = SIZE - 2 * MARGIN
TICKER_H = 46.0
GRID_HEAD = 17.0
TAG_R = 6.2
TAG_H = 12.0

CONTINENTS = ("North America", "South America", "Europe", "Africa", "Asia", "Oceania")
COLOR = {
    "North America": (31, 111, 178),
    "South America": (43, 148, 92),
    "Europe": (122, 79, 179),
    "Africa": (214, 127, 39),
    "Asia": (196, 16, 46),
    "Oceania": (0, 158, 160),
    "World": (75, 85, 99),
}
PAPER = (247, 243, 234)
WHITE = (255, 255, 255)
INK = (22, 22, 24)
INK_SOFT = (66, 64, 62)
HAIR = (176, 171, 160)
RED = (178, 24, 32)
RED_TEXT = (255, 214, 216)
OCEAN = (214, 228, 236)
LAND = (213, 206, 190)
LAND_EDGE = (146, 139, 124)
GRAT = (192, 208, 218)
AMBER = (245, 183, 0)
GREEN = (43, 182, 115)
TICKER_GRAY = (196, 200, 206)

# Headline size and leading and its most lines, the same for the summary, and
# whether the summary runs on after the headline inside one paragraph.
STYLES = {
    "panel": dict(h=13.0, hl=15.2, hmax=2, s=9.4, sl=11.4, smax=2),
    "open": dict(h=12.2, hl=14.4, hmax=3, s=9.6, sl=11.6, smax=6),
    "dense": dict(h=9.8, hl=11.8, hmax=9, s=9.8, sl=11.8, smax=9, runin=True, total=6),
}

_DEJA = "/usr/share/fonts/truetype/dejavu/"
_URW = "/usr/share/fonts/opentype/urw-base35/"
_LIB = "/usr/share/fonts/truetype/liberation/"
FONT_FILES = {
    "display": (_URW + "C059-Bold.otf", _DEJA + "DejaVuSerif-Bold.ttf", _LIB + "LiberationSerif-Bold.ttf"),
    "serif_b": (_URW + "NimbusRoman-Bold.otf", _DEJA + "DejaVuSerif-Bold.ttf", _LIB + "LiberationSerif-Bold.ttf"),
    "serif": (_URW + "NimbusRoman-Regular.otf", _DEJA + "DejaVuSerif.ttf", _LIB + "LiberationSerif-Regular.ttf"),
    "serif_i": (_URW + "NimbusRoman-Italic.otf", _LIB + "LiberationSerif-Italic.ttf", _DEJA + "DejaVuSerif.ttf"),
    "sans_b": (_URW + "NimbusSans-Bold.otf", _DEJA + "DejaVuSans-Bold.ttf", _LIB + "LiberationSans-Bold.ttf"),
    "sans": (_URW + "NimbusSans-Regular.otf", _DEJA + "DejaVuSans.ttf", _LIB + "LiberationSans-Regular.ttf"),
}

_LAND = None


def find_fonts():
    found = {}
    for role, paths in FONT_FILES.items():
        for p in paths:
            if os.path.exists(p):
                found[role] = p
                break
        else:
            raise FileNotFoundError("no %s font; looked in %s" % (role, ", ".join(paths)))
    return found


def land():
    """The world's coastlines, read once: Natural Earth 110m land, public domain."""
    global _LAND
    if _LAND is None:
        _LAND = json.loads((ROOT / "world_land.json").read_text(encoding="utf-8"))
    return _LAND


def dev(w):
    """A width in page units as a whole number of drawing pixels."""
    return max(1, round(w * SS))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


class Pen:
    """Draws onto a supersampled image in page units, offset by (ox, oy)."""

    def __init__(self, im, fonts=None, ox=0.0, oy=0.0):
        self.im = im
        self.d = ImageDraw.Draw(im)
        self.fonts = fonts
        self.ox = ox
        self.oy = oy
        self._cache = {}

    def font(self, role, size):
        key = (role, max(1, round(size * SS)))
        if key not in self._cache:
            self._cache[key] = ImageFont.truetype(self.fonts[role], key[1])
        return self._cache[key]

    def ascent(self, font):
        return font.getmetrics()[0] / SS

    def pt(self, x, y):
        return ((x + self.ox) * SS, (y + self.oy) * SS)

    def box(self, x0, y0, x1, y1):
        return [(x0 + self.ox) * SS, (y0 + self.oy) * SS, (x1 + self.ox) * SS, (y1 + self.oy) * SS]

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=0.5, radius=0):
        b = self.box(x0, y0, x1, y1)
        if radius:
            self.d.rounded_rectangle(b, radius=radius * SS, fill=fill, outline=outline, width=dev(width))
        else:
            self.d.rectangle(b, fill=fill, outline=outline, width=dev(width))

    def poly(self, pts, fill=None, outline=None, width=0.5):
        self.d.polygon([self.pt(x, y) for x, y in pts], fill=fill, outline=outline, width=dev(width))

    def ellipse(self, x0, y0, x1, y1, fill=None, outline=None, width=0.5):
        self.d.ellipse(self.box(x0, y0, x1, y1), fill=fill, outline=outline, width=dev(width))

    def circle(self, cx, cy, r, fill=None, outline=None, width=0.5):
        self.ellipse(cx - r, cy - r, cx + r, cy + r, fill, outline, width)

    def line(self, pts, fill, width=0.6):
        self.d.line([self.pt(x, y) for x, y in pts], fill=fill, width=dev(width))

    def arc(self, x0, y0, x1, y1, start, end, fill, width=0.8):
        self.d.arc(self.box(x0, y0, x1, y1), start, end, fill=fill, width=dev(width))

    def width(self, s, font):
        return font.getlength(s) / SS

    def text(self, x, y, s, font, fill, anchor="ls"):
        """Text on the baseline at (x, y); returns how far it runs."""
        self.d.text(self.pt(x, y), s, font=font, fill=fill, anchor=anchor)
        return self.width(s, font)

    def tracked(self, x, y, s, font, fill, track=0.0, right=False):
        """Letter-spaced text from (x, y), or ending at x when right is set."""
        total = sum(self.width(c, font) for c in s) + track * (len(s) - 1)
        cx = x - total if right else x
        for c in s:
            self.text(cx, y, c, font, fill)
            cx += self.width(c, font) + track
        return total


# --------------------------------------------------------------- painting helpers
def vgrad(pen, x0, y0, x1, y1, c0, c1):
    n = max(2, int((y1 - y0) * SS))
    for i in range(n):
        ya = y0 + (y1 - y0) * i / n
        yb = y0 + (y1 - y0) * (i + 1) / n
        pen.rect(x0, ya, x1, yb + 0.4, fill=mix(c0, c1, i / (n - 1)))


def sky(pen, w, h, top, bottom):
    vgrad(pen, 0, 0, w, h, top, bottom)


def dots(pen, x0, y0, x1, y1, fill, step, r):
    """A halftone screen, the print texture that gives flat areas some tooth."""
    j, y = 0, y0
    while y <= y1:
        x = x0 + (step / 2 if j % 2 else 0)
        while x <= x1:
            pen.circle(x, y, r, fill=fill)
            x += step
        y += step * 0.87
        j += 1


def skyline(pen, x0, x1, base, hmin, hmax, fill, win=None):
    """A row of towers of stepped heights, with lit windows when asked."""
    k, x = 0, x0
    while x < x1:
        bw = min((0.05 + 0.035 * ((k * 7) % 5) / 4) * (x1 - x0), x1 - x)
        bh = hmin + (hmax - hmin) * (((k * 13) % 7) / 6)
        pen.rect(x, base - bh, x + bw, base, fill=fill)
        if win:
            wx = x + 2.0
            while wx < x + bw - 2.4:
                wy = base - bh + 2.5
                while wy < base - 2.5:
                    if (int(wx) * 3 + int(wy) * 5 + k) % 4:
                        pen.rect(wx, wy, wx + 1.2, wy + 1.7, fill=win)
                    wy += 3.4
                wx += 3.2
        x += bw + 0.007 * (x1 - x0)
        k += 1


def qbez(p0, p1, p2, t):
    u = 1 - t
    return (u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1])


def figure(pen, cx, base, ht, fill, arm=False):
    """A standing person in silhouette: head, shoulders, a raised arm if asked."""
    r = ht * 0.13
    pen.circle(cx, base - ht + r, r, fill=fill)
    pen.poly([(cx - ht * 0.2, base), (cx - ht * 0.16, base - ht * 0.7), (cx + ht * 0.16, base - ht * 0.7),
              (cx + ht * 0.2, base)], fill=fill)
    if arm:
        pen.line([(cx + ht * 0.1, base - ht * 0.62), (cx + ht * 0.3, base - ht * 0.98)], fill, ht * 0.07)


# ---------------------------------------------------------------------- scenes
def sc_conflict(pen, w, h):
    """Night over a coast: interceptors arcing up, a fighter climbing away, a warship offshore."""
    sky(pen, w, h, (9, 14, 32), (62, 42, 68))
    for u, v in ((0.07, 0.16), (0.13, 0.42), (0.22, 0.1), (0.31, 0.3), (0.47, 0.12), (0.58, 0.38), (0.66, 0.08),
                 (0.74, 0.34), (0.93, 0.16), (0.9, 0.52), (0.4, 0.52), (0.52, 0.56)):
        pen.circle(w * u, h * v, 0.7, fill=(214, 214, 224))
    mr = h * 0.1
    pen.circle(w * 0.9, h * 0.2, mr, fill=(238, 232, 210))
    pen.circle(w * 0.87, h * 0.18, mr * 0.18, fill=(214, 206, 184))
    pen.circle(w * 0.93, h * 0.24, mr * 0.12, fill=(214, 206, 184))
    hor = h * 0.76
    vgrad(pen, 0, h * 0.55, w, hor, (62, 42, 68), (164, 80, 58))
    skyline(pen, -2, w + 2, hor, h * 0.05, h * 0.2, (16, 18, 32))
    pen.rect(0, hor, w, h, fill=(13, 15, 27))
    sx, sy = w * 0.66, hor + h * 0.09
    pen.poly([(sx, sy), (sx + w * 0.3, sy), (sx + w * 0.34, sy + h * 0.05), (sx - w * 0.01, sy + h * 0.05)],
             fill=(24, 27, 44))
    pen.rect(sx + w * 0.05, sy - h * 0.05, sx + w * 0.09, sy, fill=(24, 27, 44))
    pen.line([(sx - w * 0.02, sy + h * 0.075), (sx + w * 0.36, sy + h * 0.075)], (44, 50, 78), 0.6)
    for a, b, c in (((w * 0.2, hor), (w * 0.1, h * 0.5), (w * 0.36, h * 0.3)),
                    ((w * 0.5, hor), (w * 0.44, h * 0.52), (w * 0.63, h * 0.24)),
                    ((w * 0.84, hor), (w * 0.8, h * 0.58), (w * 0.72, h * 0.44))):
        for i in range(30):
            x, y = qbez(a, b, c, i / 29)
            pen.circle(x, y, 1.5 - i / 29, fill=mix((250, 222, 150), (150, 150, 170), i / 29))
    for cx, cy, r in ((w * 0.36, h * 0.3, h * 0.15), (w * 0.63, h * 0.24, h * 0.1), (w * 0.72, h * 0.44, h * 0.07)):
        for dx, dy, k in ((-0.9, -0.3, 1.0), (0.8, -0.5, 1.1), (0.1, -1.0, 1.2), (-0.5, 0.7, 0.9), (0.9, 0.6, 0.8)):
            pen.circle(cx + dx * r, cy + dy * r, r * k * 0.8, fill=(74, 66, 84))
        for k, col in ((1.0, (222, 120, 60)), (0.66, (246, 194, 90)), (0.32, (255, 246, 214))):
            pen.circle(cx, cy, r * k, fill=col)
    L, x, y = w * 0.27, w * 0.035, h * 0.2
    pen.poly([(x, y), (x + 0.34 * L, y - 0.05 * L), (x + 0.62 * L, y - 0.46 * L), (x + 0.78 * L, y - 0.46 * L),
              (x + 0.73 * L, y - 0.12 * L), (x + 0.98 * L, y - 0.34 * L), (x + 0.98 * L, y - 0.08 * L),
              (x + 0.9 * L, y), (x + 0.98 * L, y + 0.08 * L), (x + 0.98 * L, y + 0.34 * L),
              (x + 0.73 * L, y + 0.12 * L), (x + 0.78 * L, y + 0.46 * L), (x + 0.62 * L, y + 0.46 * L),
              (x + 0.34 * L, y + 0.05 * L)], fill=(10, 12, 20), outline=(128, 136, 160), width=0.6)
    pen.poly([(x, y - 0.05 * L), (x - 0.14 * L, y), (x, y + 0.05 * L)], fill=(250, 196, 90))
    dots(pen, 0, 0, w * 0.3, h * 0.26, (150, 150, 176), 3.4, 0.3)


def sc_tanker(pen, w, h):
    """A laden tanker at sunrise, an escort off its bow, the sea closing over its hull."""
    sky(pen, w, h, (64, 56, 104), (246, 158, 92))
    sr = h * 0.13
    pen.circle(w * 0.76, h * 0.47, sr * 1.9, fill=(252, 200, 130))
    pen.circle(w * 0.76, h * 0.47, sr, fill=(255, 238, 196))
    deck, keel, water = h * 0.66, h * 0.82, h * 0.75
    xl, xr = w * 0.1, w * 0.76
    vgrad(pen, 0, h * 0.55, w, h, (196, 112, 84), (36, 54, 88))
    for i in range(9):  # the sun's path on the water
        pen.rect(w * 0.76 - w * 0.012 * (1 + i * 0.5), h * 0.57 + i * h * 0.022, w * 0.76 + w * 0.012 * (1 + i * 0.5),
                 h * 0.578 + i * h * 0.022, fill=(246, 190, 128))
    pen.poly([(xl, deck), (xr - w * 0.07, deck), (xr, deck + h * 0.02), (xr - w * 0.025, keel), (xl, keel)],
             fill=(26, 27, 31))
    pen.poly([(xl, water - h * 0.012), (xr - w * 0.03, water - h * 0.012), (xr - w * 0.027, keel), (xl, keel)],
             fill=(150, 38, 34))
    for i in range(7):  # tank hatches
        pen.circle(xl + w * 0.13 + i * w * 0.07, deck - h * 0.012, h * 0.012, fill=(64, 66, 72))
    pen.line([(xl + w * 0.11, deck - h * 0.028), (xr - w * 0.09, deck - h * 0.028)], (196, 176, 130), 0.8)
    pen.line([(xl, deck), (xr, deck + h * 0.02)], (196, 176, 130), 0.8)
    pen.rect(xl + w * 0.005, deck - h * 0.19, xl + w * 0.105, deck, fill=(236, 232, 222))
    pen.rect(xl, deck - h * 0.2, xl + w * 0.11, deck - h * 0.185, fill=(214, 210, 198))
    pen.rect(xl + w * 0.025, deck - h * 0.29, xl + w * 0.065, deck - h * 0.2, fill=(178, 32, 34))
    pen.rect(xl + w * 0.025, deck - h * 0.255, xl + w * 0.065, deck - h * 0.24, fill=(30, 30, 34))
    for row in range(3):
        for col in range(5):
            pen.rect(xl + w * (0.014 + col * 0.018), deck - h * (0.175 - row * 0.05),
                     xl + w * (0.024 + col * 0.018), deck - h * (0.145 - row * 0.05), fill=(52, 70, 92))
    pen.line([(xl + w * 0.045, deck - h * 0.29), (xl + w * 0.045, deck - h * 0.37)], (30, 30, 34), 0.9)
    pen.ellipse(xl + w * 0.108, deck - h * 0.15, xl + w * 0.13, deck - h * 0.11, fill=(232, 120, 40))
    bx, by = w * 0.86, water - h * 0.01
    pen.poly([(bx - w * 0.05, by), (bx + w * 0.04, by), (bx + w * 0.025, by - h * 0.05), (bx - w * 0.04, by - h * 0.05)],
             fill=(30, 32, 40))
    pen.rect(bx - w * 0.018, by - h * 0.08, bx + w * 0.004, by - h * 0.05, fill=(240, 236, 226))
    for i in range(6):
        pen.line([(bx - w * 0.055 - i * w * 0.014, by + h * 0.006 * (i + 1)),
                  (bx - w * 0.1 - i * w * 0.014, by + h * 0.006 * (i + 1))], (236, 236, 232), 0.7)
    vgrad(pen, 0, water, w, h, (150, 84, 86), (30, 48, 82))
    for i, yy in enumerate((0.78, 0.84, 0.9, 0.96)):
        x = -w * 0.02 * i
        while x < w:
            pen.line([(x, h * yy), (x + w * (0.035 + 0.012 * (i % 2)), h * yy)], (214, 214, 226), 0.8)
            x += w * (0.08 + 0.02 * ((int(x) + i) % 3))
    for bx, by in ((w * 0.2, h * 0.2), (w * 0.24, h * 0.24), (w * 0.56, h * 0.14), (w * 0.9, h * 0.3)):
        pen.line([(bx - 3, by), (bx, by - 1.6), (bx + 3, by)], (40, 34, 50), 0.8)


def sc_exchange(pen, w, h):
    """The exchange at dusk: columns, a clock at nine, a market climbing behind the roof."""
    sky(pen, w, h, (14, 24, 50), (96, 116, 154))
    gr = h * 0.88
    skyline(pen, -2, w + 2, gr, h * 0.2, h * 0.56, (26, 40, 70), win=(236, 196, 110))
    for i, (o, c) in enumerate(((0.3, 0.4), (0.37, 0.33), (0.34, 0.5), (0.47, 0.6), (0.56, 0.53), (0.54, 0.7), (0.66, 0.84))):
        x = w * 0.63 + i * w * 0.048
        col = (74, 190, 120) if c > o else (214, 84, 72)
        pen.line([(x + w * 0.012, gr - h * (o - 0.05)), (x + w * 0.012, gr - h * (c + 0.05))], col, 0.7)
        pen.rect(x, gr - h * max(o, c), x + w * 0.024, gr - h * min(o, c), fill=col)
    bx0, bx1 = w * 0.07, w * 0.5
    col_top, col_bot = gr - h * 0.5, gr - h * 0.17
    edge = (122, 106, 80)
    pen.rect(bx0 - w * 0.03, gr - h * 0.045, bx1 + w * 0.03, gr, fill=(212, 202, 182))
    pen.rect(bx0 - w * 0.018, gr - h * 0.085, bx1 + w * 0.018, gr - h * 0.045, fill=(224, 215, 196))
    pen.rect(bx0, col_bot, bx1, gr - h * 0.085, fill=(234, 226, 208))
    for i in range(6):
        x = bx0 + (bx1 - bx0) * (i + 0.5) / 6 - w * 0.007
        pen.rect(x, col_top, x + w * 0.014, col_bot, fill=(240, 233, 218), outline=edge, width=0.5)
    pen.rect(bx0 - w * 0.01, col_top - h * 0.08, bx1 + w * 0.01, col_top, fill=(226, 217, 198), outline=edge, width=0.5)
    pen.poly([(bx0 - w * 0.016, col_top - h * 0.08), (bx1 + w * 0.016, col_top - h * 0.08),
              ((bx0 + bx1) / 2, col_top - h * 0.32)], fill=(230, 221, 202), outline=edge, width=0.5)
    ccx, ccy, cr = (bx0 + bx1) / 2, col_top - h * 0.155, h * 0.062
    pen.circle(ccx, ccy, cr, fill=(250, 246, 236), outline=(60, 52, 44), width=0.8)
    pen.line([(ccx, ccy), (ccx - cr * 0.6, ccy)], (40, 36, 34), 1.2)     # nine o'clock
    pen.line([(ccx, ccy), (ccx, ccy - cr * 0.84)], (40, 36, 34), 0.8)
    for lx in (w * 0.03, w * 0.545):  # the street lamps along the steps
        pen.line([(lx, gr - h * 0.2), (lx, gr - h * 0.005)], (24, 28, 42), 1.0)
        pen.circle(lx, gr - h * 0.215, h * 0.05, fill=(250, 214, 130))
        pen.circle(lx, gr - h * 0.215, h * 0.022, fill=(255, 246, 214))
    pen.rect(0, h * 0.9, w, h, fill=(14, 16, 24))
    x = w * 0.02
    while x < w * 0.98:
        pen.rect(x, h * 0.945, x + w * 0.012, h * 0.955, fill=(236, 196, 110))
        x += w * 0.03
    dots(pen, 0, 0, w, h * 0.16, (150, 160, 190), 3.6, 0.3)


def sc_outage(pen, w, h):
    """A bank tower at dawn, a phone that cannot connect, customers queueing at the branch."""
    sky(pen, w, h, (146, 190, 220), (250, 218, 176))
    pen.circle(w * 0.88, h * 0.24, h * 0.13, fill=(255, 232, 186))
    gr = h * 0.84
    fx, fy, fr = w * 0.065, gr - h * 0.27, h * 0.2
    pen.circle(fx, fy, fr, outline=(110, 126, 150), width=0.7)
    for a in range(0, 360, 40):
        pen.line([(fx, fy), (fx + fr * math.cos(math.radians(a)), fy + fr * math.sin(math.radians(a)))],
                 (110, 126, 150), 0.4)
    skyline(pen, w * 0.12, w, gr, h * 0.18, h * 0.5, (104, 124, 150), win=(255, 240, 200))
    pen.rect(0, gr, w, h, fill=(78, 92, 112))
    tx0, tx1 = w * 0.13, w * 0.35
    pen.rect(tx0, h * 0.3, tx1, gr, fill=(238, 232, 220))
    pen.rect(tx0, h * 0.3, tx1, h * 0.37, fill=(178, 24, 32))
    pen.circle((tx0 + tx1) / 2, h * 0.26, h * 0.05, fill=(178, 24, 32), outline=WHITE, width=0.8)
    for row in range(6):
        for col in range(5):
            pen.rect(tx0 + w * (0.014 + col * 0.041), h * (0.4 + row * 0.07), tx0 + w * (0.037 + col * 0.041),
                     h * (0.445 + row * 0.07), fill=(84, 108, 134))
    px0, py0, px1, py1 = w * 0.57, h * 0.1, w * 0.9, h * 1.04
    pen.rect(px0, py0, px1, py1, fill=(26, 28, 36), radius=h * 0.06)
    pen.rect(px0 + w * 0.012, py0 + h * 0.07, px1 - w * 0.012, py1 - h * 0.03, fill=(246, 243, 236), radius=h * 0.035)
    cx = (px0 + px1) / 2
    pen.circle(cx, h * 0.4, h * 0.11, outline=(196, 30, 40), width=2.4)
    pen.line([(cx - h * 0.078, h * 0.322), (cx + h * 0.078, h * 0.478)], (196, 30, 40), 2.4)
    for i, fw in enumerate((0.17, 0.12, 0.15, 0.1)):
        pen.rect(cx - w * fw, h * (0.6 + i * 0.085), cx + w * fw, h * (0.625 + i * 0.085), fill=(206, 204, 198),
                 radius=1.2)
    wx, wy = w * 0.47, h * 0.2
    for r in (h * 0.05, h * 0.1, h * 0.15):  # the wifi that is not there
        pen.arc(wx - r, wy - r, wx + r, wy + r, 225, 315, (255, 255, 255), 2.2)
    pen.circle(wx, wy, h * 0.014, fill=(255, 255, 255))
    pen.line([(wx - h * 0.16, wy - h * 0.16), (wx + h * 0.16, wy + h * 0.16)], (196, 30, 40), 2.8)
    pen.rect(w * 0.012, gr - h * 0.14, w * 0.075, gr, fill=(40, 46, 60))
    pen.rect(w * 0.022, gr - h * 0.12, w * 0.065, gr - h * 0.075, fill=(176, 196, 206))
    for i in range(4):
        figure(pen, w * (0.095 + i * 0.028), gr + h * 0.03, h * (0.14 + i * 0.008), (28, 32, 46))
    dots(pen, 0, 0, w * 0.4, h * 0.2, (255, 255, 255), 3.6, 0.3)


def sc_race(pen, w, h):
    """A single-seater under the floodlights, the grandstand and a chequered flag behind it."""
    sky(pen, w, h, (12, 16, 40), (58, 32, 72))
    tx0, tx1 = w * 0.05, w * 0.17
    pen.rect(tx0, h * 0.1, tx1, h * 0.74, fill=(30, 34, 58))
    for i in range(1, 6):
        pen.line([(tx0 + (tx1 - tx0) * i / 6, h * 0.1), (tx0 + (tx1 - tx0) * i / 6, h * 0.74)], (96, 106, 146), 0.4)
    for i in range(1, 12):
        pen.line([(tx0, h * (0.1 + i * 0.0533)), (tx1, h * (0.1 + i * 0.0533))], (96, 106, 146), 0.4)
    pen.rect(w * 0.42, h * 0.4, w, h * 0.72, fill=(24, 28, 48))
    pen.rect(w * 0.42, h * 0.38, w, h * 0.405, fill=(70, 78, 110))
    dots(pen, w * 0.43, h * 0.415, w, h * 0.7, (226, 190, 120), 3.0, 0.55)
    dots(pen, w * 0.445, h * 0.43, w, h * 0.7, (200, 70, 70), 3.0, 0.45)
    for mx in (w * 0.26, w * 0.9):  # floodlight masts and their cones
        pen.line([(mx, h * 0.06), (mx, h * 0.74)], (90, 96, 128), 1.1)
        pen.rect(mx - w * 0.035, h * 0.02, mx + w * 0.035, h * 0.065, fill=(40, 44, 68))
        for i in range(5):
            pen.circle(mx - w * 0.028 + i * w * 0.014, h * 0.042, h * 0.012, fill=(255, 240, 190))
        pen.poly([(mx - w * 0.03, h * 0.07), (mx + w * 0.03, h * 0.07), (mx + w * 0.19, h * 0.76), (mx - w * 0.19, h * 0.76)],
                 fill=(70, 58, 96))
    pen.poly([(0, h * 0.74), (w, h * 0.72), (w, h), (0, h)], fill=(46, 48, 58))
    x = -w * 0.02
    while x < w:  # the red-and-white kerb
        pen.poly([(x, h * 0.742), (x + w * 0.03, h * 0.741), (x + w * 0.03, h * 0.762), (x, h * 0.763)],
                 fill=(232, 228, 220) if int(x / (w * 0.03)) % 2 else (196, 30, 40))
        x += w * 0.03
    pen.rect(0, h * 0.93, w, h * 0.942, fill=(226, 222, 214))
    L = w * 0.4
    Hc = L * 0.36
    x0, y0 = w * 0.5 - L / 2, h * 0.905
    yt = y0 - Hc

    def P(u, v):
        return (x0 + u * L, yt + v * Hc)

    for yy in (0.42, 0.56, 0.72):  # speed lines
        pen.line([(x0 - w * 0.16, yt + yy * Hc), (x0 + L * 0.06, yt + yy * Hc)], (150, 150, 176), 0.8)
    body, accent = (12, 12, 16), (206, 24, 36)
    pen.rect(x0, yt, x0 + L * 0.13, yt + L * 0.016, fill=body)
    pen.rect(x0, yt, x0 + L * 0.024, yt + Hc * 0.3, fill=accent)
    pen.poly([P(0.05, 0.42), P(0.15, 0.28), P(0.3, 0.4), P(0.47, 0.86), P(0.1, 0.92)], fill=accent)
    pen.poly([P(0.25, 0.86), P(0.58, 0.72), P(0.62, 0.56), P(0.95, 0.72), P(0.99, 0.8), P(0.95, 0.86), P(0.25, 0.92)],
             fill=body)
    pen.arc(x0 + L * 0.46, yt + Hc * 0.42, x0 + L * 0.68, yt + Hc * 0.72, 180, 360, (190, 190, 196), 1.1)
    pen.rect(x0 + L * 0.12, yt + Hc * 0.88, x0 + L * 0.97, yt + Hc * 0.93, fill=body)
    pen.rect(x0 + L * 0.9, yt + Hc * 0.94, x0 + L * 1.0, yt + Hc * 0.985, fill=accent)
    pen.rect(x0 + L * 0.988, yt + Hc * 0.76, x0 + L, yt + Hc * 0.99, fill=accent)
    for wx in (0.16, 0.8):
        rw = L * 0.075
        wy = y0 - rw
        pen.circle(x0 + L * wx, wy, rw, fill=body)
        pen.circle(x0 + L * wx, wy, rw * 0.46, outline=(188, 188, 194), width=1.0)
    for i in range(5):  # sparks off the floor
        pen.circle(x0 + L * 0.05 - i * 3.2, y0 - 1.5 - i * 1.3, 0.7, fill=(250, 210, 120))
    for r in range(2):  # the chequered flag
        for c in range(7):
            pen.rect(w * 0.78 + c * w * 0.024, h * 0.05 + r * h * 0.045, w * 0.804 + c * w * 0.024,
                     h * 0.095 + r * h * 0.045, fill=(240, 238, 232) if (r + c) % 2 == 0 else (20, 20, 24))
    pen.line([(w * 0.778, h * 0.04), (w * 0.778, h * 0.2)], (200, 200, 208), 1.0)


def sc_stadium(pen, w, h):
    """A bowl under floodlights, the crowd as halftone, figures on a striped pitch."""
    sky(pen, w, h, (44, 74, 124), (126, 166, 204))
    pen.rect(0, h * 0.14, w, h * 0.52, fill=(52, 58, 78))
    pen.rect(0, h * 0.1, w, h * 0.15, fill=(30, 34, 50))
    dots(pen, 0, h * 0.165, w, h * 0.5, (228, 192, 120), 3.0, 0.6)
    dots(pen, 1.5, h * 0.2, w, h * 0.5, (206, 74, 74), 3.0, 0.5)
    dots(pen, 0.8, h * 0.23, w, h * 0.5, (232, 232, 236), 4.4, 0.45)
    for mx in (w * 0.2, w * 0.8):
        pen.line([(mx, h * 0.02), (mx, h * 0.14)], (40, 46, 66), 1.2)
        pen.rect(mx - w * 0.04, 0, mx + w * 0.04, h * 0.045, fill=(40, 46, 66))
        for i in range(4):
            pen.circle(mx - w * 0.03 + i * w * 0.02, h * 0.022, h * 0.011, fill=(255, 244, 204))
    vgrad(pen, 0, h * 0.52, w, h, (78, 156, 88), (38, 112, 56))
    c, x = 0, 0.0
    while x < w:  # mown stripes
        if c % 2 == 0:
            pen.rect(x, h * 0.52, x + w * 0.09, h, fill=(86, 166, 94))
        x += w * 0.09
        c += 1
    pen.rect(0, h * 0.52, w, h * 0.535, fill=(236, 238, 236))
    pen.line([(w * 0.5, h * 0.535), (w * 0.5, h)], (236, 238, 236), 0.9)
    pen.ellipse(w * 0.38, h * 0.64, w * 0.62, h * 0.84, outline=(236, 238, 236), width=0.9)
    for fx, fy, ht in ((0.14, 0.6, 0.05), (0.33, 0.68, 0.07), (0.57, 0.76, 0.09), (0.72, 0.62, 0.06),
                       (0.88, 0.84, 0.11), (0.45, 0.93, 0.12)):
        figure(pen, w * fx, h * fy, h * ht, (18, 20, 28), arm=fx in (0.88, 0.33))
    pen.circle(w * 0.49, h * 0.9, h * 0.014, fill=(250, 250, 248))
    pen.poly([(w * 0.74, h * 0.52), (w * 0.74, h * 0.44), (w * 0.79, h * 0.48)], fill=(206, 30, 40))


def sc_disaster(pen, w, h):
    """Smoke over a broken skyline, the ground cracked open, a rescuer with a red cross."""
    sky(pen, w, h, (104, 98, 108), (236, 154, 98))
    pen.circle(w * 0.82, h * 0.36, h * 0.15, fill=(214, 92, 62))
    for cx, cy, r in ((0.25, 0.3, 0.16), (0.42, 0.18, 0.2), (0.62, 0.3, 0.15), (0.9, 0.2, 0.13), (0.1, 0.16, 0.12)):
        pen.circle(w * cx, h * cy, h * r, fill=(128, 118, 124))
    gr = h * 0.8
    skyline(pen, -2, w + 2, gr, h * 0.16, h * 0.42, (70, 66, 78))
    pen.poly([(w * 0.62, gr), (w * 0.63, gr - h * 0.5), (w * 0.75, gr - h * 0.46), (w * 0.76, gr)], fill=(56, 52, 62))
    pen.poly([(w * 0.22, gr), (w * 0.2, gr - h * 0.4), (w * 0.3, gr - h * 0.44), (w * 0.31, gr)], fill=(56, 52, 62))
    for i in range(4):  # a facade that has lost its top floors
        pen.poly([(w * (0.38 + i * 0.045), gr), (w * (0.38 + i * 0.045), gr - h * (0.3 + 0.1 * ((i * 3) % 3))),
                  (w * (0.415 + i * 0.045), gr - h * (0.26 + 0.12 * ((i * 5) % 3))), (w * (0.415 + i * 0.045), gr)],
                 fill=(44, 42, 52))
    pen.rect(0, gr, w, h, fill=(58, 50, 46))
    for x0, y0, dx in ((0.05, 0.86, 0.2), (0.4, 0.9, 0.16), (0.7, 0.84, 0.22)):
        x, y = w * x0, h * y0
        for i in range(5):
            nx, ny = x + w * dx / 5, y + h * (0.03 if i % 2 else -0.02)
            pen.line([(x, y), (nx, ny)], (22, 20, 22), 1.0)
            pen.line([(x, y), (x + w * 0.04, y + h * (0.05 if i % 2 else -0.05))], (22, 20, 22), 0.6)
            x, y = nx, ny
    for i in range(40):  # ash in the air
        pen.circle(w * ((i * 37) % 100) / 100, h * (((i * 61) % 100) / 100 * 0.85 + 0.05), 0.5, fill=(250, 224, 170))
    figure(pen, w * 0.9, h * 0.98, h * 0.2, (30, 28, 34))
    pen.line([(w * 0.9, h * 0.82), (w * 0.9, h * 0.66)], (236, 236, 232), 1.0)
    pen.rect(w * 0.9, h * 0.64, w * 0.97, h * 0.72, fill=(206, 30, 40))
    pen.rect(w * 0.928, h * 0.657, w * 0.942, h * 0.703, fill=(250, 250, 248))
    pen.rect(w * 0.912, h * 0.673, w * 0.958, h * 0.687, fill=(250, 250, 248))


def sc_protest(pen, w, h):
    """Three ranks of marchers with placards and flags, smoke drifting across the square."""
    sky(pen, w, h, (168, 184, 200), (228, 224, 212))
    gr = h * 0.74
    pen.rect(w * 0.2, gr - h * 0.3, w * 0.8, gr, fill=(176, 174, 176))
    pen.poly([(w * 0.2, gr - h * 0.3), (w * 0.5, gr - h * 0.46), (w * 0.8, gr - h * 0.3)], fill=(160, 158, 162))
    pen.circle(w * 0.5, gr - h * 0.46, h * 0.09, fill=(160, 158, 162))
    for i in range(8):
        pen.rect(w * (0.23 + i * 0.072), gr - h * 0.27, w * (0.246 + i * 0.072), gr, fill=(204, 202, 202))
    for cx, r in ((0.12, 0.1), (0.3, 0.13), (0.55, 0.11), (0.8, 0.14), (0.97, 0.1)):
        pen.circle(w * cx, gr + h * 0.05, h * r, fill=(232, 232, 230))
    ranks = ((gr - h * 0.02, 0.16, (84, 90, 108), 0.045), (gr + h * 0.1, 0.24, (60, 66, 86), 0.062),
             (gr + h * 0.28, 0.36, (36, 40, 56), 0.085))
    for row, (base, ht, shade, gap) in enumerate(ranks):
        k, x = 0, -w * 0.01
        while x < w:
            figure(pen, x, base, h * ht * (1 + 0.12 * (k % 3)), shade, arm=(k + row) % 3 == 1)
            if (k + row) % 4 == 2:  # a placard on a stick
                px, py = x + w * gap * 0.28, base - h * ht * 1.06
                pen.line([(px, py + h * 0.04), (px, py - h * 0.1)], shade, 0.9)
                pen.rect(px - w * 0.028, py - h * 0.15, px + w * 0.028, py - h * 0.08, fill=(244, 240, 230))
                pen.rect(px - w * 0.02, py - h * 0.128, px + w * 0.02, py - h * 0.118, fill=(150, 146, 140))
            if (k + row) % 5 == 3:  # a flag
                fx, fy = x + w * gap * 0.3, base - h * ht * 1.12
                pen.line([(fx, fy + h * 0.06), (fx, fy - h * 0.1)], shade, 0.9)
                pen.poly([(fx, fy - h * 0.1), (fx + w * 0.05, fy - h * 0.085), (fx + w * 0.048, fy - h * 0.04),
                          (fx, fy - h * 0.05)], fill=(198, 32, 44) if k % 2 else (226, 170, 40))
            x += w * gap
            k += 1


def sc_globe(pen, w, h):
    """The whole page's subject in one emblem: the world in a ring, a dial of degrees around it."""
    sky(pen, w, h, (22, 44, 78), (74, 126, 164))
    R = min(w, h) * 0.44
    cx, cy = w / 2, h / 2
    mw = 2 * R * 0.96
    mh = mw * (land()["lat_range"][1] - land()["lat_range"][0]) / 360
    tile = map_image(mw, mh)
    mask = Image.new("L", tile.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, tile.size[0] - 1, tile.size[1] - 1], fill=255)
    pen.im.paste(tile, (round((cx - R) * SS), round((cy - R) * SS)), mask)
    pen.circle(cx, cy, R, outline=(236, 240, 244), width=1.2)
    for k in (0.33, 0.66):  # meridians
        pen.ellipse(cx - R * k, cy - R, cx + R * k, cy + R, outline=(236, 240, 244), width=0.5)
    pen.line([(cx - R, cy), (cx + R, cy)], (236, 240, 244), 0.5)
    for k in (0.3, 0.6):  # parallels
        half = R * math.sqrt(1 - k * k)
        for sign in (-1, 1):
            pen.line([(cx - half, cy + sign * R * k), (cx + half, cy + sign * R * k)], (236, 240, 244), 0.5)
    for a in range(0, 360, 30):  # the dial
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        pen.line([(cx + R * 1.08 * c, cy + R * 1.08 * s), (cx + R * 1.16 * c, cy + R * 1.16 * s)], (190, 212, 230), 0.7)


SCENES = {
    "conflict": sc_conflict, "tanker": sc_tanker, "exchange": sc_exchange, "outage": sc_outage, "race": sc_race,
    "stadium": sc_stadium, "disaster": sc_disaster, "protest": sc_protest, "globe": sc_globe,
}
SCENE_ALIASES = {
    "war": "conflict", "missile": "conflict", "jet": "conflict", "ship": "tanker", "market": "exchange",
    "stocks": "exchange", "bank": "outage", "cyber": "outage", "fire": "disaster", "quake": "disaster",
    "storm": "disaster", "flood": "disaster", "volcano": "disaster", "crash": "disaster", "football": "stadium",
    "sport": "stadium", "election": "protest", "vote": "protest", "parliament": "protest",
}


def scene_image(name, w, h):
    """A picture for a story, drawn on an image of its own so nothing spills."""
    drawer = SCENES.get(SCENE_ALIASES.get(name, name), sc_globe)
    im = Image.new("RGB", (max(1, round(w * SS)), max(1, round(h * SS))), PAPER)
    drawer(Pen(im), w, h)
    return im


# ------------------------------------------------------------------------- text
def _lines(pen, toks, runs, max_w):
    lines, cur, used = [], [], 0.0
    for ri, word in toks:
        ww = pen.width(word, runs[ri][1])
        sp = pen.width(" ", runs[cur[-1][0]][1]) if cur else 0.0
        if cur and used + sp + ww > max_w:
            lines.append(cur)
            cur, used, sp = [], 0.0, 0.0
        if cur:
            cur.append((cur[-1][0], " "))
            used += sp
        cur.append((ri, word))
        used += ww
    if cur:
        lines.append(cur)
    return lines


def flow(pen, runs, max_w, max_lines=None):
    """Break [(text, font, colour)] runs into lines of at most max_w.

    Words stay whole and a later run carries on along the line the earlier one
    ended, so a bold lead-in runs straight into its story. Given max_lines, the
    text is cut at a word and closed with an ellipsis.
    """
    toks = [(ri, word) for ri, (text, _, _) in enumerate(runs) for word in text.split()]
    lines = _lines(pen, toks, runs, max_w)
    if max_lines is None or len(lines) <= max_lines:
        return lines
    while len(toks) > 1:
        ri, last = toks[-1]
        toks[-1] = (ri, last.rstrip(",;:") + "\u2026")
        lines = _lines(pen, toks, runs, max_w)
        if len(lines) <= max_lines:
            return lines
        toks.pop()
    return lines


def draw_lines(pen, x, y, lines, runs, leading):
    """Draw flowed lines from (x, y), every run of a line sharing one baseline."""
    for ln in lines:
        base = y + max(pen.ascent(runs[ri][1]) for ri, _ in ln)
        cx = x
        for ri, s in ln:
            cx += pen.text(cx, base, s, runs[ri][1], runs[ri][2])
        y += leading
    return y


def draw_tag(pen, story, x, y):
    """A story's first line: number badge, region tag in its continent's colour, time in UTC."""
    col = COLOR[story["continent"]]
    cy = y + TAG_H / 2
    pen.circle(x + TAG_R, cy, TAG_R, fill=col)
    pen.text(x + TAG_R, cy + 0.5, str(story["id"]), pen.font("sans_b", TAG_R * 1.3), WHITE, anchor="mm")
    tx = x + 2 * TAG_R + 5
    tx += pen.tracked(tx, cy + 2.8, story["region"].upper(), pen.font("sans_b", 7.6), col, 0.35) + 6
    pen.text(tx, cy + 2.8, story["utc_time"], pen.font("sans", 7.6), INK_SOFT)


def story_text(pen, story, w, style, summary_lines=None):
    """A story's text below its tag line, as [(runs, lines, leading)]."""
    st = STYLES[style]
    hb = pen.font("serif_b", st["h"])
    sb = pen.font("serif", st["s"])
    if st.get("runin"):
        runs = [(story["headline"], hb, INK), (" \u2014 ", sb, INK_SOFT), (story["summary"], sb, INK_SOFT)]
        return [(runs, flow(pen, runs, w, st["total"]), st["hl"])]
    runs = [(story["headline"], hb, INK)]
    out = [(runs, flow(pen, runs, w, st["hmax"]), st["hl"])]
    runs = [(story["summary"], sb, INK_SOFT)]
    out.append((runs, flow(pen, runs, w, summary_lines or st["smax"]), st["sl"]))
    return out


def story_height(pen, story, w, style, summary_lines=None):
    blocks = story_text(pen, story, w, style, summary_lines)
    gap = 0.0 if STYLES[style].get("runin") else 1.5
    return TAG_H + sum(len(lines) * leading for _, lines, leading in blocks) + gap


def draw_story(pen, story, x, y, w, style, summary_lines=None):
    draw_tag(pen, story, x, y)
    y += TAG_H
    for i, (runs, lines, leading) in enumerate(story_text(pen, story, w, style, summary_lines)):
        if i:
            y += 1.5
        y = draw_lines(pen, x, y, lines, runs, leading)


# -------------------------------------------------------------------------- map
def map_image(w, h):
    """The world from 58 S to 84 N as a plain plate carree: land, lakes, a light graticule."""
    im = Image.new("RGB", (max(1, round(w * SS)), max(1, round(h * SS))), OCEAN)
    p = Pen(im)
    lat0, lat1 = land()["lat_range"]

    def xy(lon, lat):
        return ((lon + 180) / 360 * w, (lat1 - lat) / (lat1 - lat0) * h)

    for lon in range(-150, 151, 30):
        p.line([xy(lon, lat0), xy(lon, lat1)], GRAT, 0.45)
    for lat in (-40, -20, 20, 40, 60):
        p.line([xy(-180, lat), xy(180, lat)], GRAT, 0.45)
    p.line([xy(-180, 0), xy(180, 0)], mix(GRAT, LAND_EDGE, 0.5), 0.5)
    for ring in land()["rings"]:
        p.poly([xy(a, b) for a, b in ring], fill=LAND)
    for lake in land()["lakes"]:
        p.poly([xy(a, b) for a, b in lake], fill=OCEAN)
    for ring in land()["rings"]:
        pts = [xy(a, b) for a, b in ring]
        p.line(pts + pts[:1], LAND_EDGE, 0.4)
    return im


def place_pins(homes, w, h, r):
    """Nudge pins off one another, each staying as near its true point as the crowd allows."""
    n = len(homes)
    pos = [list(p) for p in homes]
    min_d = 2 * r + 2.0
    edge = r + 1.5
    for pull in (0.04, 0.0):  # settle near home first, then separate for good
        for _ in range(600):
            crowded = False
            for i in range(n):
                for j in range(i + 1, n):
                    dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
                    dist = math.hypot(dx, dy)
                    if dist >= min_d:
                        continue
                    crowded = True
                    if dist < 1e-3:
                        dx, dy, dist = 0.6, 0.8, 1.0
                    push = (min_d - dist) / 2 + 0.05
                    ux, uy = dx / dist, dy / dist
                    pos[i][0] -= ux * push
                    pos[i][1] -= uy * push
                    pos[j][0] += ux * push
                    pos[j][1] += uy * push
            for i in range(n):
                pos[i][0] += (homes[i][0] - pos[i][0]) * pull
                pos[i][1] += (homes[i][1] - pos[i][1]) * pull
                pos[i][0] = min(max(pos[i][0], edge), w - edge)
                pos[i][1] = min(max(pos[i][1], edge), h - edge)
            if not crowded and pull == 0.0:
                break
    for i in range(n):
        for j in range(i + 1, n):
            gap = math.hypot(pos[j][0] - pos[i][0], pos[j][1] - pos[i][1])
            if gap < 2 * r + 1.0:
                raise ValueError("map pins %d and %d overlap (%.1f px apart)" % (i + 1, j + 1, gap))
    return pos


def draw_locator(pen, stories, x, y, map_h):
    """The map with its pins, and beside it the ledger of story numbers by continent."""
    lat0, lat1 = land()["lat_range"]
    w = map_h * 360 / (lat1 - lat0)
    label = pen.font("sans_b", 7.6)
    pen.tracked(x, y + 7.5, "WHERE IT HAPPENED \u00b7 STORY NUMBERS MATCH THE PINS", label, INK_SOFT, 0.7)
    y0 = y + GRID_HEAD
    pen.im.paste(map_image(w, map_h), (round(x * SS), round(y0 * SS)))
    pen.rect(x, y0, x + w, y0 + map_h, outline=LAND_EDGE, width=0.8)

    def xy(lon, lat):
        return ((lon + 180) / 360 * w, (lat1 - lat) / (lat1 - lat0) * map_h)

    r = 6.4 if len(stories) > 16 else 7.6
    homes = [xy(s["lon"], s["lat"]) for s in stories]
    placed = place_pins(homes, w, map_h, r)
    for s, (hx, hy), (px, py) in zip(stories, homes, placed):
        col = COLOR[s["continent"]]
        if math.hypot(px - hx, py - hy) > 0.5:
            pen.line([(x + hx, y0 + hy), (x + px, y0 + py)], (78, 72, 64), 0.5)
        pen.circle(x + hx, y0 + hy, 1.7, fill=col, outline=WHITE, width=0.6)
    num = pen.font("sans_b", r * 1.3)
    for s, (px, py) in zip(stories, placed):
        pen.circle(x + px, y0 + py, r, fill=COLOR[s["continent"]], outline=WHITE, width=1.0)
        pen.text(x + px, y0 + py + 0.5, str(s["id"]), num, WHITE, anchor="mm")

    lx = x + w + GUTTER + 2
    lw = SIZE - MARGIN - lx
    pen.tracked(lx, y + 7.5, "STORIES BY CONTINENT", label, INK_SOFT, 0.7)
    used = [c for c in CONTINENTS + ("World",) if any(s["continent"] == c for s in stories)]
    rows = used or list(CONTINENTS)
    f_note = pen.font("serif_i", 8.2)
    runs = [("The dot is where it happened; a pin pushed clear of a crowd is joined to its dot by a hairline. "
             "Sources: " + " \u00b7 ".join(sorted({s["source"] for s in stories})) + ".", f_note, INK_SOFT)]
    notes = flow(pen, runs, lw, 2) if map_h >= 200 else []
    note_h = len(notes) * 10.4 + (3 if notes else 0)
    rh = (map_h - note_h) / len(rows)
    k = min(max(rh / 24.0, 0.86), 1.5)  # the type and the chips grow with the row's room
    chip_w, chip_h, chip_step = 13.5 * k, 12.0 * k, 16.5 * k
    f_name, f_chip, f_count = (pen.font("sans_b", max(8.8, 8.6 * k)), pen.font("sans_b", max(8.2, 8.0 * k)),
                               pen.font("sans_b", max(7.6, 7.4 * k)))
    track_r = SIZE - MARGIN - 56
    for i, c in enumerate(rows):
        cy = y0 + rh * (i + 0.5)
        col = COLOR[c]
        pen.rect(lx, cy - 4.5 * k, lx + 9 * k, cy + 4.5 * k, fill=col)
        pen.text(lx + 14 * k, cy + 3.3 * k, c.upper(), f_name, INK)
        ids = [s["id"] for s in stories if s["continent"] == c]
        pen.rect(lx + 128 * k - 5, cy - chip_h / 2 - 2.5, track_r, cy + chip_h / 2 + 2.5, fill=mix(PAPER, col, 0.16))
        cx = lx + 128 * k
        for sid in ids:
            pen.rect(cx, cy - chip_h / 2, cx + chip_w, cy + chip_h / 2, fill=col, radius=2.5)
            pen.text(cx + chip_w / 2, cy + 0.4, str(sid), f_chip, WHITE, anchor="mm")
            cx += chip_step
        if not ids:
            pen.text(lx + 128 * k, cy + 3.0, "none yet", f_note, INK_SOFT)
        pen.tracked(SIZE - MARGIN, cy + 3.0 * k, "%d STOR%s" % (len(ids), "Y" if len(ids) == 1 else "IES"),
                    f_count, INK_SOFT, 0.4, right=True)
        if i:
            pen.rect(lx, y0 + rh * i, SIZE - MARGIN, y0 + rh * i + 0.5, fill=HAIR)
    if notes:
        draw_lines(pen, lx, y0 + map_h - note_h + 3, notes, runs, 10.4)


# ---------------------------------------------------------------------- sections
def draw_masthead(pen, data, n_stories, n_continents):
    """Nameplate, dateline, the edition's tally, and the date-check badge."""
    left, right = MARGIN, SIZE - MARGIN
    ed = data["edition"]
    pen.rect(left, TOP, right, TOP + 0.9, fill=INK)
    pen.tracked(right, TOP + 10.5, "COMPILED AS OF %s UTC" % ed["as_of_utc"], pen.font("sans_b", 7.6), INK_SOFT, 0.8,
                right=True)

    badge_w, badge_h = 232.0, 78.0
    bx, by = right - badge_w, TOP + 15.5
    size = 60.0
    while pen.width("THE WORLD IN ONE DAY", pen.font("display", size)) > bx - 16 - left and size > 24:
        size -= 0.5  # the nameplate takes what room the badge leaves
    pen.text(left - 1.6, TOP + 57, "THE WORLD IN ONE DAY", pen.font("display", size), INK)
    x = left + pen.text(left, TOP + 75, ed["date_long"], pen.font("sans_b", 12.4), INK)
    if ed.get("label"):
        pen.text(x + 2, TOP + 75, "\u00b7  " + ed["label"], pen.font("sans", 10.2), RED)
    summary = "%d DATED STORIES \u00b7 %d CONTINENTS \u00b7 ALL TIMES UTC" % (n_stories, n_continents)
    pen.tracked(left, TOP + 89.5, summary, pen.font("sans_b", 9.4), INK, 0.55)

    pen.rect(bx, by, right, by + badge_h, fill=RED)
    pen.rect(bx + 2.5, by + 2.5, right - 2.5, by + badge_h - 2.5, outline=RED_TEXT, width=0.7)
    pen.tracked(bx + 12, by + 17, "DATE CHECK", pen.font("sans_b", 9.6), WHITE, 1.6)
    pen.circle(right - 18, by + 13.5, 7.2, fill=WHITE)
    pen.line([(right - 22.4, by + 13.6), (right - 19.4, by + 16.6), (right - 13.4, by + 9.8)], RED, 1.9)
    big, small = ed["badge"]
    pen.text(bx + 11, by + 49, big, pen.font("sans_b", 21), WHITE)
    pen.tracked(bx + 12, by + 66.5, small, pen.font("sans_b", 11.2), RED_TEXT, 1.7)

    pen.rect(left, TOP + 97, right, TOP + 99.4, fill=INK)
    pen.rect(left, TOP + 101.5, right, TOP + 102.3, fill=INK)
    return TOP + 106


def draw_panels(pen, stories, x0, y, w, h, summary_lines):
    """The lead stories as picture panels: the drawing above, the words beneath."""
    pw = (w - (len(stories) - 1) * GUTTER) / len(stories)
    pad = 7.0
    for i, s in enumerate(stories):
        x = x0 + i * (pw + GUTTER)
        tw = pw - 2 * pad
        lines = summary_lines
        text_h = story_height(pen, s, tw, "panel", lines)
        if h - text_h - 2 * pad - 1 < 82:  # keep the picture; shorten the words instead
            lines = 1
            text_h = story_height(pen, s, tw, "panel", lines)
        art_h = max(60.0, h - text_h - 2 * pad - 1)
        pen.rect(x, y, x + pw, y + h, fill=WHITE, outline=HAIR, width=0.8)
        pen.im.paste(scene_image(s.get("scene", "globe"), pw - 2, art_h), (round((x + 1) * SS), round((y + 1) * SS)))
        pen.circle(x + 13, y + 13, 8.6, fill=COLOR[s["continent"]], outline=WHITE, width=1.3)
        pen.text(x + 13, y + 13.5, str(s["id"]), pen.font("sans_b", 11), WHITE, anchor="mm")
        draw_story(pen, s, x + pad, y - 1 + art_h + pad, tw, "panel", lines)


def draw_grid(pen, stories, x0, y, w, style, leads):
    """The stories in numbered order, tagged, ruled off, read across and then down."""
    label = pen.font("sans_b", 7.2)
    pen.tracked(x0, y + 7.5, "THE DAY'S STORIES \u00b7 EACH VERIFIED TO ITS UTC DATE", label, INK_SOFT, 0.7)
    note = "1\u20133 ARE PICTURED ABOVE \u00b7 " if leads else ""
    pen.tracked(x0 + w, y + 7.5, note + "NUMBERS MATCH THE MAP", label, INK_SOFT, 0.7, right=True)
    pen.rect(x0, y + 10.5, x0 + w, y + 12, fill=INK)
    colw = (w - 2 * GUTTER) / 3
    y += GRID_HEAD
    for r0 in range(0, len(stories), 3):
        row = stories[r0:r0 + 3]
        for c, s in enumerate(row):
            draw_story(pen, s, x0 + c * (colw + GUTTER), y, colw, style)
        y += max(story_height(pen, s, colw, style) for s in row) + 5.5
        pen.rect(x0, y - 1.5, x0 + w, y - 1.0, fill=HAIR)
    return y


def draw_ticker(pen, ticker):
    """The black strip along the foot: markets on one line, sport on the other."""
    y0 = SIZE - TICKER_H
    pen.rect(0, y0, SIZE, SIZE, fill=INK)
    groups = [(label, col, ticker.get(key, []))
              for key, label, col in (("markets", "MARKETS", AMBER), ("sport", "SPORT", GREEN))]
    groups = [g for g in groups if g[2]]
    for gi, (label, col, items) in enumerate(groups):
        cy = y0 + TICKER_H * (gi + 0.5) / len(groups)
        size = 10.2
        while True:  # step the type down until the line fits
            fb, fr, fl = pen.font("sans_b", size), pen.font("sans", size - 0.7), pen.font("sans_b", 8.2)
            lw = pen.width(label, fl) + 0.5 * (len(label) - 1) + 12
            total = MARGIN + lw + 10
            for n, it in enumerate(items):
                total += (14 if n else 0) + pen.width(it["value"], fb) + 4 + pen.width(it["note"], fr)
            if total <= SIZE - MARGIN or size <= 7.6:
                break
            size -= 0.4
        base = cy + size * 0.36
        pen.rect(MARGIN, cy - 7.5, MARGIN + lw, cy + 7.5, fill=col, radius=2)
        pen.tracked(MARGIN + 6, cy + 3.0, label, fl, INK, 0.5)
        x = MARGIN + lw + 10
        for n, it in enumerate(items):
            if n:
                pen.rect(x, cy - 5.5, x + 1, cy + 5.5, fill=(110, 114, 122))
                x += 14
            x += pen.text(x, base, it["value"], fb, WHITE) + 4
            x += pen.text(x, base, it["note"], fr, TICKER_GRAY) + 2


def render(data):
    """Lay the page out: what the story list needs first, the rest to pictures and map."""
    if Image is None:
        raise ImportError("Pillow is not installed")
    stories = data["stories"]
    im = Image.new("RGB", (SIZE * SS, SIZE * SS), PAPER)
    pen = Pen(im, find_fonts())
    n_continents = len({s["continent"] for s in stories} & set(CONTINENTS))
    y = draw_masthead(pen, data, len(stories), n_continents) + 9
    bottom = SIZE - TICKER_H - 9

    leads, grid = stories[:3], stories[3:]
    colw = (INNER - 2 * GUTTER) / 3
    style = "open" if len(grid) < 12 else "dense"

    def grid_height(sty):
        return GRID_HEAD + sum(max(story_height(pen, s, colw, sty) for s in grid[r:r + 3]) + 5.5
                               for r in range(0, len(grid), 3)) if grid else 0.0

    gh = grid_height(style)
    if style == "open" and bottom - y - gh - GRID_HEAD - (9 if grid else 0) < 304:
        style, gh = "dense", grid_height(style="dense")
    # the page below the masthead is: panels, a gap, the map's heading and the map, a gap, the grid
    rest = bottom - y - gh - GRID_HEAD - (9 if grid else 0) - 9
    panels_h = min(max(rest * 0.54, 152), 340, rest * 0.6)
    map_h = min(max(rest - panels_h, 152), 330)
    panels_h = rest - map_h

    if leads:
        draw_panels(pen, leads, MARGIN, y, INNER, panels_h, 2 if grid else 4)
        y += panels_h + 9
    if not stories:
        f = pen.font("serif_i", 15)
        pen.text(SIZE / 2, (y + bottom) / 2, "No story has been verified for this edition yet.", f, INK_SOFT, anchor="mm")
    if stories:
        draw_locator(pen, stories, MARGIN, y, map_h)
        y += map_h + GRID_HEAD + (9 if grid else 0)
    if grid:
        draw_grid(pen, grid, MARGIN, y, INNER, style, bool(leads))
    draw_ticker(pen, data.get("ticker", {}))
    return im.resize((SIZE, SIZE), Image.LANCZOS)


# ----------------------------------------------------------------------- output
def load_data(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for pos, s in enumerate(data["stories"], 1):
        if s["id"] != pos:
            raise ValueError("story ids must run 1, 2, 3 ...; found %r in position %d" % (s.get("id"), pos))
        if s["continent"] not in COLOR:
            raise ValueError("story %d names a continent this page does not colour: %r" % (pos, s["continent"]))
        if not (-90 <= s["lat"] <= 90 and -180 <= s["lon"] <= 180):
            raise ValueError("story %d has a latitude or longitude out of range" % pos)
    return data


def build_png(data_path):
    im = render(load_data(data_path))
    buf = io.BytesIO()
    im.save(buf, format="PNG", compress_level=9)
    return buf.getvalue()


def main(argv):
    os.umask(0o022)
    default = ROOT / "news_data.json"
    data_path = Path(argv[1]) if len(argv) > 1 else default
    try:
        png = build_png(data_path)
    except Exception as e:  # the page already drawn stands in wherever this one cannot be
        if data_path != default:
            raise
        print("note: cannot draw here (%s: %s); writing the committed entry.png" % (type(e).__name__, e),
              file=sys.stderr)
        png = (ROOT / "entry.png").read_bytes()
    for target in (Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")) / "entry.png", ROOT / "entry.png"):
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(png)
            os.chmod(target, 0o644)
        except OSError as e:  # a read-only checkout, or no /output to create: say so and carry on
            print("note: could not write %s (%s)" % (target, e.strerror), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
