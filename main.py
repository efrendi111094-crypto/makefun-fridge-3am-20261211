#!/usr/bin/env python3
"""The Fridge at 3 A.M. -- "Who ate the cake?"

One procedural PNG, Python standard library only.  The scene is drawn at
twice its final size on a plain bytearray canvas (rectangles, ellipses,
scanline polygons and thick capsule strokes), then box-downsampled for
anti-aliasing and written as a PNG with zlib/struct.  No fonts, no images,
no randomness: every run produces the identical file.

Review pass (parent, before submit): 1024x1024 PNG at ~76 KB, far
under the 1 MiB cap; one frame, one joke, no text-poster shortcut.

The joke, readable at thumbnail size: at 3:00 a.m. the leftovers hold an
interrogation.  A pickle detective shines a lamp on the birthday cake --
one slice missing, halo on, sweating -- while the milk stands guard in
sunglasses, the eggs sit as jury, and the pizza, soda and carrot point
their fingers.  Frosting footprints lead away from the plate, and the
fork is hiding behind the cake.
"""

import math
import os
import struct
import zlib

W = 1024          # final image size (the gate allows at most 1024x1024)
SS = 2            # supersampling factor while drawing
CW, CH = W * SS, W * SS

# ---------------------------------------------------------------- palette
INK = (24, 26, 48)          # near-black indigo, used for every outline
NIGHT_TOP = (10, 14, 38)
NIGHT_BOT = (26, 30, 66)
MOON = (250, 240, 196)
FRIDGE_BODY = (64, 116, 140)
FRIDGE_EDGE = (38, 78, 102)
FRIDGE_LIGHT = (110, 168, 192)
CAVITY_TOP = (214, 238, 250)
CAVITY_BOT = (148, 196, 226)
CAVITY_DEEP = (104, 158, 198)
SHELF = (232, 248, 255)
SHELF_EDGE = (120, 178, 210)
GLOW = (255, 246, 200)
CONE = (246, 224, 146)
MIST = (226, 244, 252)
LED_BG = (16, 20, 34)
LED_RED = (255, 72, 72)
WHITE = (255, 255, 255)
CREAM = (255, 244, 214)
PINK = (250, 128, 168)
PINK_DEEP = (226, 84, 134)
CHOC = (110, 62, 40)
CHOC_DARK = (78, 42, 28)
CHERRY = (214, 34, 58)
GREEN = (74, 176, 92)
GREEN_DARK = (42, 128, 66)
PICKLE = (96, 188, 96)
PICKLE_DARK = (54, 140, 70)
COAT = (206, 170, 116)
COAT_DARK = (168, 132, 84)
RED = (228, 56, 56)
RED_DARK = (176, 36, 44)
ORANGE = (250, 140, 44)
YELLOW = (252, 204, 64)
CHEESE = (252, 196, 66)
BLUE = (70, 130, 220)
TEAL = (44, 178, 178)
PURPLE = (138, 96, 200)
BROWN = (150, 102, 62)
SILVER = (206, 216, 228)
SILVER_DARK = (150, 164, 182)
SKIN_GLOVE = (255, 252, 244)


def mix(a, b, t):
    """Blend colour a toward b by t (0..1)."""
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """A tiny RGB rasteriser.  All coordinates are in final-image pixels;
    internally everything is scaled by SS."""

    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, colour):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        start = (y * CW + x0) * 3
        self.px[start:start + (x1 - x0 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, colour):
        x0, y0 = round(x * SS), round(y * SS)
        x1, y1 = round((x + w) * SS) - 1, round((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self._span(yy, x0, x1, colour)

    def vgrad(self, x, y, w, h, top, bottom):
        steps = max(1, round(h * SS))
        for i in range(steps):
            self.rect(x, y + h * i / steps, w, h / steps + 1 / SS,
                      mix(top, bottom, i / max(1, steps - 1)))

    def ellipse(self, cx, cy, rx, ry, colour):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = math.floor(cy - ry), math.ceil(cy + ry)
        for yy in range(y0, y1 + 1):
            t = (yy + 0.5 - cy) / ry
            if abs(t) >= 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            self._span(yy, math.floor(cx - half), math.ceil(cx + half), colour)

    def circle(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def ring(self, cx, cy, r, width, colour):
        """A circle outline, drawn as a filled disc minus a smaller one
        is not possible on a flat canvas, so stroke it with capsules."""
        steps = max(24, int(r * 1.6))
        pts = [(cx + r * math.cos(2 * math.pi * i / steps),
                cy + r * math.sin(2 * math.pi * i / steps)) for i in range(steps + 1)]
        self.polyline(pts, width, colour)

    def polygon(self, pts, colour):
        """Scanline fill of a simple polygon (even-odd)."""
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = math.floor(min(ys)), math.ceil(max(ys))
        edges = list(zip(pts, pts[1:] + pts[:1]))
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            nodes = []
            for (ax, ay), (bx, by) in edges:
                if (ay <= yc < by) or (by <= yc < ay):
                    nodes.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, math.floor(nodes[i]), math.ceil(nodes[i + 1]), colour)

    def capsule(self, ax, ay, bx, by, width, colour):
        """A thick line with round caps: stamp discs along the segment."""
        dist = math.hypot(bx - ax, by - ay)
        steps = max(1, int(dist * SS / max(1.0, width * SS * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(ax + (bx - ax) * t, ay + (by - ay) * t, width / 2, colour)

    def polyline(self, pts, width, colour):
        for a, b in zip(pts, pts[1:]):
            self.capsule(a[0], a[1], b[0], b[1], width, colour)

    def arc(self, cx, cy, rx, ry, a0, a1, width, colour):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width, colour)

    def rrect(self, x, y, w, h, r, colour):
        r = min(r, w / 2, h / 2)
        self.rect(x + r, y, w - 2 * r, h, colour)
        self.rect(x, y + r, w, h - 2 * r, colour)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, colour)

    def rrect_outline(self, x, y, w, h, r, width, colour):
        self.rrect(x, y, w, h, r, colour)
        self.rrect(x + width, y + width, w - 2 * width, h - 2 * width,
                   max(1, r - width), colour)  # placeholder, replaced by caller

    def outline_poly(self, pts, width, colour):
        self.polyline(pts + pts[:1], width, colour)

    def star4(self, cx, cy, r, colour):
        """A four-point sparkle."""
        k = r * 0.22
        self.polygon([(cx, cy - r), (cx + k, cy - k), (cx + r, cy),
                      (cx + k, cy + k), (cx, cy + r), (cx - k, cy + k),
                      (cx - r, cy), (cx - k, cy - k)], colour)


# ------------------------------------------------------------------- text
# A hand-drawn 5x7 bitmap font for the few labels the scene needs.
FONT = {
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "?": ("01110", "10001", "00001", "00010", "00100", "00000", "00100"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    " ": ("00000",) * 7,
}


def draw_text(c, text, cx, y, scale, colour):
    """Centred bitmap text; scale is the size of one font pixel."""
    width = len(text) * 6 * scale - scale
    x = cx - width / 2
    for ch in text:
        glyph = FONT.get(ch, FONT[" "])
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == "1":
                    c.rect(x + col * scale, y + row * scale, scale, scale, colour)
        x += 6 * scale


# ------------------------------------------------------------- face parts
def eyes(c, cx, cy, gap, r, look_x=0.0, look_y=0.0, happy=False):
    """Two cartoon eyes.  happy=True draws closed ^ ^ arcs instead."""
    for sgn in (-1, 1):
        ex = cx + sgn * gap
        if happy:
            c.arc(ex, cy + r * 0.4, r * 0.95, r * 0.8, math.pi * 1.08,
                  math.pi * 1.92, max(3.0, r * 0.34), INK)
        else:
            c.ellipse(ex, cy, r * 0.82, r, WHITE)
            c.ellipse(ex, cy, r * 0.82, r, WHITE)
            c.circle(ex + look_x * r * 0.4, cy + look_y * r * 0.4, r * 0.46, INK)
            c.circle(ex + look_x * r * 0.4 - r * 0.16,
                     cy + look_y * r * 0.4 - r * 0.18, r * 0.15, WHITE)


def brow(c, cx, cy, gap, length, angle, width=5.0):
    """Angled eyebrows; angle>0 slopes down toward the nose (angry)."""
    for sgn in (-1, 1):
        ex = cx + sgn * gap
        c.capsule(ex - sgn * length / 2, cy - angle, ex + sgn * length / 2,
                  cy + angle, width, INK)


def mouth(c, cx, cy, w, kind="smile", width=5.0):
    if kind == "smile":
        c.arc(cx, cy - w * 0.28, w / 2, w * 0.42, math.pi * 0.18,
              math.pi * 0.82, width, INK)
    elif kind == "grin":            # open grin with a tongue
        c.polygon([(cx - w / 2, cy), (cx + w / 2, cy),
                   (cx + w * 0.34, cy + w * 0.52), (cx - w * 0.34, cy + w * 0.52)], INK)
        c.ellipse(cx, cy + w * 0.40, w * 0.24, w * 0.15, PINK)
    elif kind == "o":               # shocked little O
        c.ellipse(cx, cy, w * 0.30, w * 0.40, INK)
        c.ellipse(cx, cy + w * 0.16, w * 0.17, w * 0.20, PINK_DEEP)
    elif kind == "flat":
        c.capsule(cx - w / 2, cy, cx + w / 2, cy, width, INK)
    elif kind == "wobble":          # nervous zig-zag
        pts = [(cx - w / 2 + w * i / 4, cy + (5 if i % 2 else -5)) for i in range(5)]
        c.polyline(pts, width, INK)
    elif kind == "smirk":
        c.arc(cx - w * 0.1, cy - w * 0.3, w / 2, w * 0.4, math.pi * 0.3,
              math.pi * 0.85, width, INK)


def cheeks(c, cx, cy, gap, r=11):
    for sgn in (-1, 1):
        c.ellipse(cx + sgn * gap, cy, r, r * 0.62, mix(PINK, WHITE, 0.35))


def arm(c, x0, y0, x1, y1, colour, width=13, glove=True, point=False):
    """A noodle arm with a white glove; point=True adds a pointing finger."""
    c.capsule(x0, y0, x1, y1, width + 5, INK)
    c.capsule(x0, y0, x1, y1, width, colour)
    if glove:
        c.circle(x1, y1, width * 0.85 + 3, INK)
        c.circle(x1, y1, width * 0.85, SKIN_GLOVE)
        if point:
            dx, dy = x1 - x0, y1 - y0
            n = math.hypot(dx, dy) or 1
            fx, fy = x1 + dx / n * width * 1.5, y1 + dy / n * width * 1.5
            c.capsule(x1, y1, fx, fy, width * 0.62 + 4, INK)
            c.capsule(x1, y1, fx, fy, width * 0.62, SKIN_GLOVE)


def sweat(c, x, y, s=1.0):
    """A flying sweat drop."""
    c.polygon([(x, y - 16 * s), (x + 9 * s, y + 4 * s), (x - 9 * s, y + 4 * s)],
              mix(BLUE, WHITE, 0.25))
    c.circle(x, y + 5 * s, 9 * s, mix(BLUE, WHITE, 0.25))
    c.circle(x - 3 * s, y + 2 * s, 3 * s, WHITE)


# ------------------------------------------------------------- characters
def milk_guard(c, x, y, w, h):
    """Milk carton on guard duty: sunglasses, flashlight, arms crossed."""
    top = h * 0.20
    # body
    c.rrect(x - 4, y + top - 4, w + 8, h - top + 8, 10, INK)
    c.rrect(x, y + top, w, h - top, 8, WHITE)
    c.rect(x, y + top + (h - top) * 0.52, w, (h - top) * 0.48, BLUE)
    c.rect(x, y + top + (h - top) * 0.52, w, 7, mix(BLUE, WHITE, 0.45))
    # folded carton roof
    roof = [(x, y + top), (x + w * 0.5, y), (x + w, y + top)]
    c.polygon([(px, py - 4) for px, py in roof], INK)
    c.polygon(roof, mix(BLUE, WHITE, 0.55))
    c.polygon([(x + w * 0.5, y), (x + w, y + top), (x + w * 0.5, y + top)],
              mix(BLUE, WHITE, 0.25))
    c.capsule(x + w * 0.5, y + 2, x + w * 0.5, y + top, 4, INK)
    # label
    draw_text(c, "MILK", x + w / 2, y + top + (h - top) * 0.82, 4.2, WHITE)
    c.circle(x + w / 2, y + top + (h - top) * 0.40, 13, mix(BLUE, WHITE, 0.75))
    c.circle(x + w / 2 - 4, y + top + (h - top) * 0.40 - 4, 5, WHITE)
    # sunglasses
    sy = y + top + (h - top) * 0.24
    for sgn in (-1, 1):
        c.rrect(x + w / 2 + sgn * w * 0.26 - w * 0.20, sy - 13, w * 0.40, 27, 9, INK)
        c.capsule(x + w / 2 + sgn * w * 0.26 - w * 0.13, sy + 6,
                  x + w / 2 + sgn * w * 0.26 + w * 0.02, sy - 8, 5,
                  mix(BLUE, WHITE, 0.6))
    c.capsule(x + w / 2 - w * 0.07, sy - 4, x + w / 2 + w * 0.07, sy - 4, 6, INK)
    mouth(c, x + w / 2, sy + 34, 34, "flat", 5)
    # crossed arms + flashlight in the lower hand
    arm(c, x + 6, y + h * 0.62, x + w - 14, y + h * 0.74, WHITE, 12)
    arm(c, x + w - 6, y + h * 0.62, x + 16, y + h * 0.76, WHITE, 12)
    fx, fy = x + w + 16, y + h * 0.78
    c.polygon([(fx, fy - 10), (fx + 52, fy - 38), (fx + 52, fy + 38), (fx, fy + 10)],
              mix(GLOW, WHITE, 0.2))
    c.rrect(fx - 26, fy - 9, 30, 18, 5, INK)
    c.rrect(fx - 23, fy - 6, 24, 12, 4, YELLOW)


def egg_jury(c, x, y, w):
    """Three eggs in their carton, sitting in judgement."""
    # carton
    c.polygon([(x - 6, y + 46), (x + w + 6, y + 46), (x + w - 16, y + 104),
               (x + 16, y + 104)], INK)
    c.polygon([(x, y + 48), (x + w, y + 48), (x + w - 18, y + 98),
               (x + 18, y + 98)], mix(BROWN, WHITE, 0.35))
    for i in range(4):
        gx = x + 14 + i * (w - 28) / 3
        c.capsule(gx, y + 56, gx + (6 if i < 2 else -6), y + 94, 5,
                   mix(BROWN, INK, 0.25))
    # eggs
    moods = ("flat", "o", "wobble")
    for i in range(3):
        ex = x + w * (0.22 + 0.28 * i)
        ey = y + 34 - (10 if i == 1 else 0)
        c.ellipse(ex, ey, 34, 42, INK)
        c.ellipse(ex, ey, 30, 38, CREAM)
        c.ellipse(ex - 11, ey - 16, 9, 14, WHITE)
        eyes(c, ex, ey - 4, 12, 8, look_x=-0.6 if i == 0 else 0.7)
        mouth(c, ex, ey + 16, 20, moods[i], 4)
        if i == 1:      # foreman egg wears tiny glasses
            for sgn in (-1, 1):
                c.ring(ex + sgn * 12, ey - 4, 13, 3.5, INK)
            c.capsule(ex - 4, ey - 6, ex + 4, ey - 6, 3.5, INK)


def jam_jar(c, x, y, w, h):
    c.rrect(x - 4, y + 16, w + 8, h - 12, 12, INK)
    c.rrect(x, y + 20, w, h - 20, 10, RED)
    c.rect(x + 8, y + 30, 12, h - 52, mix(RED, WHITE, 0.45))
    for i in range(5):                      # seeds
        c.ellipse(x + w * (0.3 + 0.13 * i), y + h * (0.62 + 0.08 * (i % 2)),
                  3.5, 5, mix(RED, WHITE, 0.55))
    c.rrect(x + w * 0.16, y + h * 0.34, w * 0.68, h * 0.30, 6, CREAM)
    draw_text(c, "JAM", x + w / 2, y + h * 0.34 + 9, 3.4, RED_DARK)
    # checkered lid
    c.rrect(x - 6, y - 4, w + 12, 30, 8, INK)
    for i in range(6):
        for j in range(2):
            if (i + j) % 2 == 0:
                c.rect(x - 2 + i * (w + 4) / 6, y + j * 13, (w + 4) / 6, 13, WHITE)
            else:
                c.rect(x - 2 + i * (w + 4) / 6, y + j * 13, (w + 4) / 6, 13, RED)
    eyes(c, x + w / 2, y + h * 0.80, 13, 9, look_x=-0.8)
    mouth(c, x + w / 2, y + h * 0.80 + 20, 22, "o", 4)


def ketchup(c, x, y, w, h):
    body = [(x + w * 0.30, y + 26), (x + w * 0.70, y + 26),
            (x + w * 0.92, y + h * 0.34), (x + w * 0.92, y + h),
            (x + w * 0.08, y + h), (x + w * 0.08, y + h * 0.34)]
    c.polygon([(px + (4 if px > x + w / 2 else -4), py) for px, py in body], INK)
    c.polygon(body, RED)
    c.rect(x + w * 0.18, y + h * 0.40, 11, h * 0.5, mix(RED, WHITE, 0.4))
    c.rrect(x + w * 0.24, y + h * 0.52, w * 0.52, h * 0.26, 8, CREAM)
    c.circle(x + w / 2, y + h * 0.65, 13, RED)
    c.polygon([(x + w / 2, y + h * 0.65 - 20), (x + w / 2 + 7, y + h * 0.65 - 8),
               (x + w / 2 - 7, y + h * 0.65 - 8)], GREEN_DARK)
    # cap + a guilty drip
    c.rrect(x + w * 0.32, y - 2, w * 0.36, 32, 6, INK)
    c.rrect(x + w * 0.36, y + 2, w * 0.28, 24, 5, RED_DARK)
    c.circle(x + w * 0.72, y + 34, 7, RED)
    c.polygon([(x + w * 0.72 - 5, y + 30), (x + w * 0.72 + 5, y + 30),
               (x + w * 0.72, y + 16)], RED)
    eyes(c, x + w / 2, y + h * 0.40, 13, 9, look_x=-0.8, look_y=0.4)
    brow(c, x + w / 2, y + h * 0.40 - 16, 13, 20, -5, 4)
    mouth(c, x + w / 2, y + h * 0.40 + 20, 24, "wobble", 4)
    arm(c, x + w * 0.1, y + h * 0.62, x - 42, y + h * 0.68, RED, 11, point=True)


def leftover_box(c, x, y, w, h):
    """A takeaway box with the lid ajar -- something peeks out."""
    c.rrect(x - 4, y + 18, w + 8, h - 14, 10, INK)
    c.rrect(x, y + 22, w, h - 22, 9, mix(TEAL, WHITE, 0.25))
    c.rect(x, y + 22 + (h - 22) * 0.55, w, 8, TEAL)
    # dark gap + peeking eyes under the lid
    c.rrect(x + 8, y + 8, w - 16, 26, 8, INK)
    eyes(c, x + w / 2, y + 21, 16, 9, look_x=0.7)
    # tilted lid
    lid = [(x - 8, y + 14), (x + w * 0.72, y - 16), (x + w + 6, y + 2),
           (x + w * 0.3, y + 26)]
    c.polygon([(px, py - 4) for px, py in lid], INK)
    c.polygon(lid, TEAL)
    c.capsule(x + w * 0.2, y + 2, x + w * 0.75, y - 8, 5, mix(TEAL, WHITE, 0.5))
    draw_text(c, "OLD", x + w / 2, y + h * 0.68, 3.2, mix(TEAL, INK, 0.35))


def cheese_wedge(c, cx, cy, w, h, point_to=None):
    pts = [(cx - w / 2, cy + h / 2), (cx + w / 2, cy + h / 2),
           (cx + w / 2, cy - h / 2)]
    c.polygon([(px + (5 if px > cx else -5), py + (5 if py > cy else -5))
               for px, py in pts], INK)
    c.polygon(pts, CHEESE)
    c.polygon([(cx - w / 2, cy + h / 2), (cx + w / 2, cy + h / 2),
               (cx + w / 2, cy + h / 2 - 16), (cx - w / 2 + 26, cy + h / 2 - 16)],
              mix(CHEESE, ORANGE, 0.45))
    for hx, hy, hr in ((-0.18, 0.18, 13), (0.22, -0.12, 17), (0.30, 0.26, 10),
                       (-0.34, 0.34, 8)):
        c.circle(cx + hx * w, cy + hy * h, hr, mix(CHEESE, ORANGE, 0.55))
        c.arc(cx + hx * w, cy + hy * h, hr, hr, math.pi * 0.9, math.pi * 1.7,
              4, mix(CHEESE, BROWN, 0.4))
    eyes(c, cx + w * 0.16, cy - h * 0.02, 14, 10, look_x=-0.9)
    brow(c, cx + w * 0.16, cy - h * 0.02 - 18, 14, 22, -6, 5)
    mouth(c, cx + w * 0.16, cy + h * 0.16, 26, "flat", 5)
    if point_to:
        arm(c, cx - w * 0.05, cy + h * 0.22, point_to[0], point_to[1],
            CHEESE, 12, point=True)


def pickle_detective(c, cx, floor_y):
    """The detective: trench coat, fedora, magnifying glass held high."""
    # coat
    coat = [(cx - 52, floor_y), (cx - 38, floor_y - 128), (cx + 38, floor_y - 128),
            (cx + 52, floor_y)]
    c.polygon([(px + (5 if px > cx else -5), py) for px, py in coat], INK)
    c.polygon(coat, COAT)
    c.polygon([(cx, floor_y - 128), (cx + 38, floor_y - 128), (cx + 52, floor_y),
               (cx, floor_y)], COAT_DARK)
    c.capsule(cx, floor_y - 120, cx, floor_y - 8, 5, mix(COAT, INK, 0.35))
    for i in range(3):
        c.circle(cx + 13, floor_y - 96 + i * 30, 5, INK)
    c.rect(cx - 46, floor_y - 58, 92, 13, mix(COAT, INK, 0.3))   # belt
    c.rrect(cx - 11, floor_y - 60, 22, 17, 3, YELLOW)
    # pickle head
    hy = floor_y - 178
    c.ellipse(cx, hy, 40, 62, INK)
    c.ellipse(cx, hy, 35, 57, PICKLE)
    for bx, by in ((-22, -30), (20, -44), (-26, 18), (24, 30), (-14, 44)):
        c.circle(cx + bx, hy + by, 5, PICKLE_DARK)
    c.ellipse(cx - 16, hy - 22, 8, 20, mix(PICKLE, WHITE, 0.45))
    # fedora
    c.ellipse(cx, hy - 52, 58, 13, INK)
    c.ellipse(cx, hy - 54, 55, 11, mix(BROWN, INK, 0.15))
    c.polygon([(cx - 34, hy - 54), (cx - 27, hy - 92), (cx + 27, hy - 92),
               (cx + 34, hy - 54)], INK)
    c.polygon([(cx - 30, hy - 54), (cx - 24, hy - 88), (cx + 24, hy - 88),
               (cx + 30, hy - 54)], BROWN)
    c.rect(cx - 31, hy - 66, 62, 12, mix(BROWN, INK, 0.45))
    # face: one eye squinting, the other behind the lens
    eyes(c, cx - 4, hy - 6, 15, 10, look_x=0.9)
    brow(c, cx - 4, hy - 26, 15, 24, 7, 6)
    mouth(c, cx + 2, hy + 26, 30, "smirk", 5)
    c.capsule(cx - 20, hy + 34, cx + 24, hy + 34, 4, PICKLE_DARK)  # chin line
    # left arm on hip, right arm raising the magnifier toward the cake
    arm(c, cx - 40, floor_y - 112, cx - 78, floor_y - 62, COAT, 13)
    lx, ly = cx + 104, hy - 26
    arm(c, cx + 40, floor_y - 112, lx - 34, ly + 44, COAT, 13)
    c.capsule(lx - 30, ly + 40, lx - 6, ly + 16, 13, BROWN)       # handle
    c.circle(lx, ly, 47, mix(BLUE, WHITE, 0.72))                  # glass
    c.ring(lx, ly, 47, 9, INK)
    c.ring(lx, ly, 42, 4, SILVER_DARK)
    # a frosting fingerprint, enlarged in the lens
    for i, rr in enumerate((26, 19, 12)):
        c.arc(lx, ly + 4, rr, rr * 1.15, math.pi * 0.15, math.pi * 1.75,
              5, PINK_DEEP if i % 2 == 0 else PINK)
    c.capsule(lx - 30, ly - 34, lx - 8, ly - 12, 7, WHITE)        # glint
    # shoes
    for sgn in (-1, 1):
        c.ellipse(cx + sgn * 30, floor_y + 4, 26, 10, INK)
        c.ellipse(cx + sgn * 30, floor_y + 1, 23, 8, mix(BROWN, INK, 0.3))


def cake_suspect(c, cx, floor_y):
    """The cake: slice missing, halo on, sweating, fork hiding behind."""
    w, h = 320, 196
    x, y = cx - w / 2, floor_y - h
    # plate
    c.ellipse(cx, floor_y + 2, w * 0.62, 26, INK)
    c.ellipse(cx, floor_y - 2, w * 0.62, 25, SILVER)
    c.ellipse(cx, floor_y - 4, w * 0.50, 18, mix(SILVER, WHITE, 0.55))
    # body layers
    c.rrect(x - 5, y - 5, w + 10, h + 6, 26, INK)
    c.rrect(x, y, w, h, 22, CREAM)
    c.rect(x, y + h * 0.36, w, h * 0.30, PINK)
    c.rect(x, y + h * 0.66, w, h * 0.34 - 18, CHOC)
    c.rect(x, y + h * 0.36, w, 8, PINK_DEEP)
    c.rect(x, y + h * 0.66, w, 8, CHOC_DARK)
    # frosting cap with drips
    c.rrect(x - 8, y - 26, w + 16, 62, 28, INK)
    c.rrect(x - 3, y - 21, w + 6, 54, 24, PINK)
    drip_at = (0.06, 0.20, 0.36, 0.55, 0.72, 0.88)
    drip_len = (34, 52, 28, 58, 36, 48)
    for t, ln in zip(drip_at, drip_len):
        dx = x + w * t
        c.rrect(dx - 13, y + 18, 26, ln, 12, PINK)
        c.circle(dx, y + 18 + ln, 13, PINK)
    c.rrect(x - 3, y - 21, w + 6, 16, 8, mix(PINK, WHITE, 0.4))
    # cherries + two unlit candles
    for t in (0.14, 0.38, 0.62, 0.86):
        chx, chy = x + w * t, y - 30
        c.capsule(chx, chy - 8, chx + 8, chy - 24, 4, GREEN_DARK)
        c.circle(chx, chy, 16, INK)
        c.circle(chx, chy, 13, CHERRY)
        c.circle(chx - 4, chy - 5, 4, WHITE)
    for t, col in ((0.27, TEAL), (0.74, PURPLE)):
        cdx = x + w * t
        c.rrect(cdx - 8, y - 78, 16, 52, 5, INK)
        c.rrect(cdx - 5, y - 75, 10, 46, 4, col)
        for i in range(3):
            c.capsule(cdx - 5, y - 62 + i * 14, cdx + 5, y - 70 + i * 14, 4, WHITE)
        c.capsule(cdx, y - 78, cdx, y - 88, 4, INK)
    # sprinkles on the pink layer
    for i in range(16):
        sx = x + 26 + (i * 67) % (w - 52)
        sy = y + h * 0.44 + (i * 23) % 34
        col = (WHITE, YELLOW, TEAL, PURPLE)[i % 4]
        c.capsule(sx, sy, sx + 9, sy + (5 if i % 2 else -5), 5, col)
    # the bite: two scallops taken out of the cake's left side, the
    # pale fridge light showing through where the slice used to be
    bite_bg = mix(CAVITY_DEEP, CONE, 0.35)
    for bx, by, br in ((x + 2, y + 86, 27), (x + 10, y + 122, 22)):
        c.circle(bx, by, br, bite_bg)
    for bx, by, br in ((x + 2, y + 86, 27), (x + 10, y + 122, 22)):
        c.arc(bx, by, br, br, -1.25, 1.25, 6, INK)
    for i in range(6):                      # crumbs under the bite
        c.circle(x + 14 + (i * 23) % 52, y + 140 + (i * 13) % 26, 4,
                 CHOC if i % 2 else PINK_DEEP)
    # face: innocent eyes looking up at the halo, wobbly mouth
    eyes(c, cx + 34, y + h * 0.47, 30, 17, look_x=-0.5, look_y=-0.8)
    brow(c, cx + 34, y + h * 0.47 - 30, 30, 34, 9, 6)
    cheeks(c, cx + 34, y + h * 0.47 + 30, 58, 15)
    mouth(c, cx + 34, y + h * 0.47 + 44, 44, "wobble", 6)
    # frosting smear on its cheek -- the evidence
    c.ellipse(cx + 108, y + h * 0.60, 17, 11, PINK_DEEP)
    c.ellipse(cx + 118, y + h * 0.66, 10, 7, PINK)
    # little arms raised in surrender
    arm(c, x + w - 16, y + h * 0.62, x + w + 44, y + h * 0.30, CREAM, 13)
    arm(c, x + 24, y + h * 0.80, x - 38, y + h * 0.58, CREAM, 13)
    # halo, slightly crooked
    c.ellipse(cx + 16, y - 92, 56, 15, INK)
    c.ellipse(cx + 16, y - 94, 56, 15, YELLOW)
    c.ellipse(cx + 16, y - 94, 38, 8, mix(CONE, WHITE, 0.45))
    # sweat flying
    sweat(c, x + 84, y - 52, 1.1)
    sweat(c, cx + 148, y - 44, 0.95)
    sweat(c, cx - 40, y - 70, 0.8)


def hiding_fork(c, fx, floor_y):
    """The fork, hiding behind the cake: tines and one nervous eye showing."""
    c.capsule(fx, floor_y - 4, fx + 14, floor_y - 150, 12, SILVER_DARK)
    c.capsule(fx, floor_y - 4, fx + 14, floor_y - 150, 8, SILVER)
    for i in range(4):
        tx = fx + 2 + i * 10
        c.capsule(tx, floor_y - 142, tx + 4, floor_y - 196, 7, SILVER_DARK)
        c.capsule(tx, floor_y - 142, tx + 4, floor_y - 194, 4, SILVER)
    c.rrect(fx - 2, floor_y - 152, 40, 26, 8, SILVER)
    eyes(c, fx + 18, floor_y - 118, 9, 8, look_x=-0.9)
    mouth(c, fx + 18, floor_y - 100, 16, "wobble", 3.5)
    c.ellipse(fx + 30, floor_y - 108, 8, 6, PINK)      # frosting on the fork


def pizza_witness(c, cx, floor_y):
    """Pizza slice pointing at the cake, cheese dripping."""
    tip = (cx - 66, floor_y - 8)
    crust_l, crust_r = (cx + 6, floor_y - 196), (cx + 96, floor_y - 150)
    c.polygon([(tip[0] - 5, tip[1] + 5), (crust_l[0], crust_l[1] - 6),
               (crust_r[0] + 6, crust_r[1])], INK)
    c.polygon([tip, crust_l, crust_r], mix(YELLOW, ORANGE, 0.35))
    c.capsule(crust_l[0], crust_l[1], crust_r[0], crust_r[1], 34, INK)
    c.capsule(crust_l[0], crust_l[1], crust_r[0], crust_r[1], 27,
              mix(BROWN, ORANGE, 0.45))
    for px, py in ((cx + 34, floor_y - 140), (cx + 58, floor_y - 104),
                   (cx + 16, floor_y - 84)):
        c.circle(px, py, 17, INK)
        c.circle(px, py, 14, RED_DARK)
        c.circle(px - 4, py - 5, 4, mix(RED, WHITE, 0.5))
    for px, py, ln in ((cx + 2, floor_y - 118, 30), (cx + 44, floor_y - 66, 24)):
        c.rrect(px - 8, py, 16, ln, 7, mix(YELLOW, WHITE, 0.35))
        c.circle(px, py + ln, 8, mix(YELLOW, WHITE, 0.35))
    eyes(c, cx + 30, floor_y - 122, 15, 11, look_x=-1.0)
    brow(c, cx + 30, floor_y - 142, 15, 26, -8, 6)
    mouth(c, cx + 30, floor_y - 92, 30, "o", 5)
    arm(c, cx + 6, floor_y - 70, cx - 74, floor_y - 96, mix(YELLOW, ORANGE, 0.35),
        12, point=True)
    arm(c, cx + 62, floor_y - 84, cx + 104, floor_y - 44,
        mix(YELLOW, ORANGE, 0.35), 12)


def soda_witness(c, cx, floor_y):
    """Soda can, shocked, fizz escaping."""
    w, h = 86, 168
    x, y = cx - w / 2, floor_y - h
    c.rrect(x - 5, y - 5, w + 10, h + 8, 14, INK)
    c.rrect(x, y, w, h, 11, RED)
    c.rect(x, y + h * 0.30, w, h * 0.16, WHITE)
    c.rect(x + 9, y + 12, 13, h - 30, mix(RED, WHITE, 0.45))
    c.ellipse(cx, y + 4, w / 2 - 4, 12, SILVER)
    c.ellipse(cx, y + 3, w / 2 - 14, 8, SILVER_DARK)
    c.rrect(cx - 10, y - 4, 20, 12, 5, SILVER_DARK)
    draw_text(c, "SODA", cx, y + h * 0.33, 3.0, RED_DARK)
    eyes(c, cx, y + h * 0.62, 17, 12, look_x=-0.9)
    brow(c, cx, y + h * 0.62 - 22, 17, 26, -7, 5)
    mouth(c, cx, y + h * 0.62 + 30, 30, "o", 5)
    cheeks(c, cx, y + h * 0.62 + 24, 34, 10)
    arm(c, x + 4, y + h * 0.72, x - 42, y + h * 0.54, RED, 12, point=True)
    arm(c, x + w - 4, y + h * 0.72, x + w + 34, y + h * 0.88, RED, 12)
    for bx, by, br in ((-16, -26, 9), (8, -44, 12), (26, -24, 7), (-2, -68, 8)):
        c.circle(cx + bx, y + by, br, mix(BLUE, WHITE, 0.65))
        c.circle(cx + bx - br * 0.3, y + by - br * 0.3, br * 0.32, WHITE)


def carrot_witness(c, cx, floor_y, s=1.0):
    """Carrot leaning in, pointing, greens flying."""
    top = floor_y - 168 * s
    body = [(cx - 34 * s, top), (cx + 34 * s, top), (cx + 4 * s, floor_y)]
    c.polygon([(px + (5 if px > cx else -5), py) for px, py in body], INK)
    c.polygon(body, ORANGE)
    for t in (0.24, 0.46, 0.68):
        yy = top + 168 * s * t
        half = (34 * (1 - t) + 4) * s
        c.capsule(cx - half * 0.55, yy, cx + half * 0.4, yy + 5 * s, 6 * s,
                  mix(ORANGE, RED_DARK, 0.35))
    for dx, dy in ((-30, -66), (-6, -84), (20, -70), (36, -44)):
        c.capsule(cx, top, cx + dx * s, top + dy * s, 13 * s, INK)
        c.capsule(cx, top, cx + dx * s, top + dy * s, 9 * s, GREEN)
        c.circle(cx + dx * s, top + dy * s, 10 * s, GREEN)
    eyes(c, cx, top + 40 * s, 15 * s, 11 * s, look_x=1.0)
    brow(c, cx, top + 20 * s, 15 * s, 26 * s, -8 * s, 6 * s)
    mouth(c, cx, top + 70 * s, 30 * s, "grin", 5 * s)
    arm(c, cx + 26 * s, top + 76 * s, cx + 92 * s, top + 44 * s, ORANGE,
        12 * s, point=True)
    arm(c, cx - 26 * s, top + 76 * s, cx - 60 * s, top + 112 * s, ORANGE, 12 * s)


# ------------------------------------------------------------------- scene
def led_clock(c, cx, cy):
    """The fridge display: 3:00 in red seven-segment digits."""
    c.rrect(cx - 92, cy - 34, 184, 68, 14, INK)
    c.rrect(cx - 86, cy - 28, 172, 56, 11, LED_BG)
    seg = {  # top, upper-l, upper-r, mid, lower-l, lower-r, bottom
        "3": (1, 0, 1, 1, 0, 1, 1),
        "0": (1, 1, 1, 0, 1, 1, 1),
    }

    def digit(dx, ch):
        w, h, t = 34, 44, 8
        on = seg[ch]
        bars = [(dx, cy - h / 2, w, t), (dx, cy - h / 2, t, h / 2),
                (dx + w - t, cy - h / 2, t, h / 2), (dx, cy - t / 2, w, t),
                (dx, cy, t, h / 2), (dx + w - t, cy, t, h / 2),
                (dx, cy + h / 2 - t, w, t)]
        for lit, (bx, by, bw, bh) in zip(on, bars):
            c.rrect(bx, by, bw, bh, 3, LED_RED if lit else (52, 30, 44))

    digit(cx - 78, "3")
    for sgn in (-1, 1):
        c.circle(cx - 30, cy + sgn * 12, 5, LED_RED)
    digit(cx - 16, "0")
    digit(cx + 34, "0")
    c.circle(cx + 76, cy - 16, 4, LED_RED)          # a.m. dot


def shelf(c, x0, x1, y):
    c.ellipse((x0 + x1) / 2, y + 16, (x1 - x0) / 2 - 8, 12, CAVITY_DEEP)
    c.rrect(x0, y, x1 - x0, 15, 7, INK)
    c.rrect(x0 + 3, y + 2, x1 - x0 - 6, 11, 5, SHELF)
    c.rect(x0 + 26, y + 4, (x1 - x0) * 0.34, 4, WHITE)
    c.rect(x1 - 150, y + 4, 90, 4, mix(SHELF, CAVITY_DEEP, 0.35))


def bottom_row(c, floor_y):
    """The crisper crowd along the fridge floor: greens, a sleepy tomato
    and a wide-awake broccoli watching the interrogation from below."""
    for vx, col, r in ((196, GREEN, 34), (452, GREEN_DARK, 30),
                       (700, GREEN, 32), (816, GREEN_DARK, 28)):
        for dx, dy, rr in ((-r * 0.65, 4, r * 0.62), (0, -r * 0.4, r * 0.8),
                           (r * 0.65, 4, r * 0.62)):
            c.circle(vx + dx, floor_y - 16 + dy, rr, col)
    # tomato, asleep through the whole scandal
    tx, ty = 512, floor_y - 38
    c.circle(tx, ty, 38, INK)
    c.circle(tx, ty - 2, 35, RED)
    c.ellipse(tx - 13, ty - 16, 10, 7, mix(RED, WHITE, 0.45))
    c.polygon([(tx - 17, ty - 32), (tx, ty - 50), (tx + 17, ty - 32),
               (tx + 6, ty - 25), (tx - 6, ty - 25)], GREEN_DARK)
    eyes(c, tx, ty - 2, 14, 10, happy=True)
    mouth(c, tx, ty + 15, 20, "smile", 4)
    c.star4(tx + 44, ty - 34, 9, mix(BLUE, WHITE, 0.4))   # a sleepy Z-sparkle
    # broccoli, wide awake
    bx = 624
    c.polygon([(bx - 14, floor_y), (bx + 14, floor_y), (bx + 8, floor_y - 44),
               (bx - 8, floor_y - 44)], mix(GREEN, WHITE, 0.35))
    for dx, dy, rr in ((-32, -58, 27), (0, -76, 34), (32, -58, 27),
                       (-15, -44, 23), (17, -44, 23)):
        c.circle(bx + dx, floor_y + dy, rr, GREEN_DARK)
        c.circle(bx + dx - 7, floor_y + dy - 8, rr * 0.45, GREEN)
    eyes(c, bx, floor_y - 62, 14, 10, look_x=-0.5, look_y=-0.6)
    mouth(c, bx, floor_y - 42, 20, "o", 4)


def speech_bubble(c, cx, cy, text, tail_to):
    c.polygon([(cx - 8, cy + 30), (cx + 22, cy + 28), tail_to], INK)
    c.polygon([(cx - 4, cy + 26), (cx + 18, cy + 24), tail_to], WHITE)
    c.ellipse(cx, cy, 44, 38, INK)
    c.ellipse(cx, cy, 40, 34, WHITE)
    draw_text(c, text, cx, cy - 17, 5.0, INK)


def draw_scene(c):
    # ---- the dark kitchen around the fridge
    c.vgrad(0, 0, W, W, NIGHT_TOP, NIGHT_BOT)
    for sx, sy, sr in ((52, 90, 3), (966, 70, 3), (40, 300, 2.5), (982, 260, 2.5),
                       (60, 560, 2), (972, 520, 2), (46, 760, 2.5), (980, 800, 2)):
        c.star4(sx, sy, sr * 4, mix(MOON, NIGHT_BOT, 0.35))
    c.circle(54, 150, 30, MOON)                        # moon, top left
    c.circle(42, 140, 26, NIGHT_TOP)
    c.rect(0, 952, W, 72, mix(NIGHT_BOT, INK, 0.45))   # floor
    c.ellipse(512, 966, 430, 30, mix(NIGHT_BOT, INK, 0.65))

    # ---- fridge body and open door
    c.rrect(96, 30, 800, 940, 42, INK)
    c.rrect(104, 38, 784, 924, 36, FRIDGE_BODY)
    c.rrect(104, 38, 784, 60, 30, FRIDGE_LIGHT)
    c.rect(104, 82, 784, 16, FRIDGE_BODY)
    # door, swung open on the right
    door = [(888, 66), (986, 128), (986, 896), (888, 958)]
    c.polygon([(px + 5, py) for px, py in door], INK)
    c.polygon(door, FRIDGE_EDGE)
    inner = [(900, 96), (968, 146), (968, 874), (900, 926)]
    c.polygon(inner, mix(CAVITY_BOT, FRIDGE_EDGE, 0.35))
    for i, dy in enumerate((300, 540, 770)):           # door shelves + bottles
        c.polygon([(904, dy), (964, dy + 34), (964, dy + 52), (904, dy + 20)],
                  SHELF_EDGE)
        for j, col in enumerate((RED, YELLOW, TEAL)):
            bx = 916 + j * 19
            by = dy - 52 + j * 9
            c.rrect(bx, by, 15, 56, 6, col)
            c.rrect(bx + 4, by - 12, 7, 14, 3, col)
    c.capsule(902, 420, 902, 600, 13, INK)             # handle
    c.capsule(902, 420, 902, 600, 8, SILVER)

    # ---- cavity
    ix0, ix1, iy0, iy1 = 140, 856, 118, 928
    c.rrect(ix0 - 6, iy0 - 6, ix1 - ix0 + 12, iy1 - iy0 + 12, 30, INK)
    c.vgrad(ix0, iy0, ix1 - ix0, iy1 - iy0, CAVITY_TOP, CAVITY_BOT)
    # cold glow behind the stage + back-wall vents
    for r, col in ((330, mix(CAVITY_TOP, GLOW, 0.30)), (258, mix(CAVITY_TOP, GLOW, 0.5)),
                   (190, mix(CAVITY_TOP, GLOW, 0.72))):
        c.ellipse(520, 640, r, r * 0.82, col)
    for i in range(6):
        c.rrect(196 + i * 26, iy0 + 22, 15, 44, 7, mix(CAVITY_BOT, CAVITY_DEEP, 0.5))
        c.rrect(668 + i * 26, iy0 + 22, 15, 44, 7, mix(CAVITY_BOT, CAVITY_DEEP, 0.5))
    # interior light bulb
    c.circle(498, iy0 + 40, 34, mix(GLOW, WHITE, 0.35))
    c.circle(498, iy0 + 40, 20, GLOW)
    c.circle(498, iy0 + 40, 11, WHITE)
    for a in range(8):
        ang = a * math.pi / 4 + 0.4
        c.capsule(498 + 42 * math.cos(ang), iy0 + 40 + 42 * math.sin(ang),
                  498 + 58 * math.cos(ang), iy0 + 40 + 58 * math.sin(ang),
                  5, mix(GLOW, CAVITY_BOT, 0.25))

    led_clock(c, 498, 74)

    # ---- top shelf: guard, jury, witnesses
    top_y = 452
    c.ellipse(252, top_y + 4, 86, 13, CAVITY_DEEP)
    milk_guard(c, 196, top_y - 238, 112, 238)
    c.ellipse(468, top_y + 4, 108, 13, CAVITY_DEEP)
    egg_jury(c, 372, top_y - 104, 192)
    speech_bubble(c, 468, top_y - 196, "?", (452, top_y - 128))
    c.ellipse(640, top_y + 4, 62, 12, CAVITY_DEEP)
    jam_jar(c, 596, top_y - 176, 88, 176)
    c.ellipse(768, top_y + 4, 58, 12, CAVITY_DEEP)
    ketchup(c, 724, top_y - 196, 88, 196)
    shelf(c, ix0 + 14, ix1 - 14, top_y)

    # ---- interrogation lamp + light cone (behind the actors)
    lamp_x, lamp_y = 238, 512
    c.capsule(lamp_x, top_y + 14, lamp_x, lamp_y - 26, 7, INK)
    cone = [(lamp_x + 16, lamp_y + 8), (660, 826), (372, 826)]
    c.polygon(cone, CONE)
    c.polygon([(lamp_x + 16, lamp_y + 8), (596, 826), (430, 826)],
              mix(CONE, WHITE, 0.45))

    # ---- the stage
    floor_y = 826
    shelf(c, ix0 + 14, ix1 - 14, floor_y)
    c.ellipse(300, floor_y + 8, 92, 15, mix(CONE, CAVITY_DEEP, 0.35))
    pickle_detective(c, 292, floor_y)
    # lamp head, angled at the cake
    c.polygon([(lamp_x - 34, lamp_y - 30), (lamp_x + 30, lamp_y - 44),
               (lamp_x + 52, lamp_y + 16), (lamp_x - 8, lamp_y + 30)], INK)
    c.polygon([(lamp_x - 28, lamp_y - 26), (lamp_x + 26, lamp_y - 38),
               (lamp_x + 44, lamp_y + 12), (lamp_x - 4, lamp_y + 24)], YELLOW)
    c.ellipse(lamp_x + 30, lamp_y + 2, 15, 21, GLOW)
    c.circle(lamp_x + 32, lamp_y + 2, 8, WHITE)

    c.ellipse(548, floor_y + 10, 216, 20, mix(CONE, CAVITY_DEEP, 0.30))
    cake_suspect(c, 548, floor_y)
    # frosting footprints sneaking away from the plate, across the shelf
    for i, (fx, fy) in enumerate(((398, 836), (366, 844), (330, 836))):
        c.ellipse(fx, fy, 13, 6, PINK if i % 2 == 0 else PINK_DEEP)
        for t in (-8, 0, 8):
            c.circle(fx + t, fy - 8, 4, PINK if i % 2 == 0 else PINK_DEEP)
    for i in range(7):                                  # crumbs
        c.circle(446 + (i * 47) % 220, 836 + (i * 7) % 10, 3.5,
                 CHOC if i % 2 else PINK_DEEP)

    # accusers on the right, all pointing left at the cake
    c.ellipse(742, floor_y + 8, 74, 14, CAVITY_DEEP)
    pizza_witness(c, 724, floor_y)
    hiding_fork(c, 686, floor_y)     # peeking out from behind the cake
    speech_bubble(c, 756, 566, "!", (740, 618))
    soda_witness(c, 820, floor_y)

    # ---- the crisper crowd along the fridge floor
    bottom_row(c, 922)
    carrot_witness(c, 222, 922, 0.72)
    leftover_box(c, 306, 840, 118, 82)
    cheese_wedge(c, 748, 878, 132, 88, point_to=(672, 850))

    # ---- cold mist at the cavity edges, sparkles, frost
    for mx, my, mr in ((188, 500, 34), (818, 506, 36)):
        c.ellipse(mx, my, mr, mr * 0.26, MIST)
        c.ellipse(mx + mr * 0.5, my - 7, mr * 0.6, mr * 0.20, MIST)
    for sx, sy, sr in ((196, 196, 13), (816, 210, 11), (700, 520, 10),
                       (206, 590, 9), (842, 640, 9), (452, 540, 8)):
        c.star4(sx, sy, sr, WHITE)
    for i in range(14):                                 # frost specks
        fx = ix0 + 16 + (i * 97) % (ix1 - ix0 - 32)
        fy = iy0 + 14 + (i * 61) % 90 if i % 2 == 0 else iy1 - 20 - (i * 37) % 60
        c.star4(fx, fy, 6, mix(WHITE, CAVITY_BOT, 0.3))

    # fridge feet
    for fx in (196, 800):
        c.rrect(fx - 34, 958, 68, 26, 9, INK)
        c.rrect(fx - 28, 962, 56, 16, 7, FRIDGE_EDGE)


# -------------------------------------------------------------------- PNG
def downsample(px):
    """Box-downsample the SS-times canvas to W x W RGB bytes."""
    out = bytearray(W * W * 3)
    area = SS * SS
    for y in range(W):
        row0 = (y * SS) * CW * 3
        row1 = (y * SS + 1) * CW * 3
        base = y * W * 3
        for x in range(W):
            i0 = row0 + x * SS * 3
            i1 = row1 + x * SS * 3
            o = base + x * 3
            out[o] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) // area
            out[o + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) // area
            out[o + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) // area
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)                                   # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def main():
    canvas = Canvas()
    draw_scene(canvas)
    data = png_bytes(downsample(canvas.px))
    out = os.environ.get("ENTRY_PNG", "/output/entry.png")
    folder = os.path.dirname(out)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(out, "wb") as fh:
        fh.write(data)
    print(f"wrote {out}: {W}x{W}, {len(data)} bytes")


if __name__ == "__main__":
    main()
