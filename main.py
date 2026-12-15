#!/usr/bin/env python3
"""Deny Everything: a golden retriever, an exploded sofa cushion, no regrets.

Pure-stdlib editorial-cartoon renderer. The scene is drawn with scanline
filled shapes, thick stroked curves and wavy "fluff" blobs on a 2048x2048
canvas, box-downsampled to 1024x1024 for anti-aliasing, and written as a
PNG encoded by hand (zlib + struct). No assets, no network, no fonts --
even the speech-bubble lettering is stroked from a tiny vector alphabet.

Scene composition, back to front: warm dotted wall and floorboards with a
rug set the room; the teal sofa and its rust cushions form the stage; a
pale burst behind the dog sells the moment of explosion; white fluff
blobs and drifting feathers fill the midground and foreground; and the
golden retriever sits centre-frame on the wreckage, one paw raised in
denial, under a speech bubble that delivers the punchline. Drawing in
that painter's order means each layer cleanly occludes the one behind
it, so no masking pass is needed.
"""
import math
import os
import random
import struct
import sys
import zlib

S = 2                      # supersampling factor
W = H = 1024 * S           # working canvas; output is 1024x1024
rng = random.Random(20261215)

# Palette: warm room, teal sofa, rust cushions, golden dog, white fluff.
INK = (58, 36, 24)
WALL = (246, 227, 194)
WALL_DOT = (238, 210, 166)
FLOOR = (178, 116, 64)
FLOOR_DARK = (150, 92, 46)
RUG = (38, 110, 112)
RUG_EDGE = (201, 92, 54)
RUG_DOT = (240, 205, 150)
SOFA = (31, 122, 125)
SOFA_LIGHT = (53, 163, 160)
SOFA_DARK = (22, 92, 96)
CUSHION = (217, 108, 63)
CUSHION_DARK = (178, 78, 42)
CUSHION_LIGHT = (235, 140, 88)
BURST = (255, 233, 168)
FLUFF = (255, 255, 255)
FLUFF_SHADE = (217, 230, 236)
FLUFF_LINE = (138, 165, 177)
GOLD = (232, 168, 62)
GOLD_DARK = (201, 123, 38)
GOLD_DEEP = (168, 94, 28)
CREAM = (255, 241, 214)
PINK = (240, 150, 150)
NOSE = (46, 32, 28)
WHITE = (255, 255, 255)
GREEN = (74, 140, 74)
GREEN_DARK = (52, 110, 56)
WOOD = (122, 78, 44)
LAMP = (250, 196, 90)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def _row(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        self.px[base:base + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        for yy in range(int(y * S), int((y + h) * S)):
            self._row(yy, x * S, (x + w) * S - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._row(yy, cx - dx, cx + dx, color)

    def polygon(self, pts, color):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if y0 == y1:
                    continue
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._row(yy, xs[i], xs[i + 1], color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def line(self, pts, color, width=5):
        r = width / 2
        for i in range(len(pts) - 1):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / max(1.0, r * 0.7)))
            for k in range(steps + 1):
                t = k / steps
                self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, color)

    def outline_poly(self, pts, color=INK, width=5):
        self.line(pts + [pts[0]], color, width)

    def outline_ellipse(self, cx, cy, rx, ry, color=INK, width=5,
                        a0=0, a1=2 * math.pi):
        pts = []
        steps = max(24, int((a1 - a0) * max(rx, ry) / 6))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.line(pts, color, width)

    def rounded_rect(self, x, y, w, h, r, color, outline=None, width=5):
        pts = []
        for cx, cy, a0 in [(x + w - r, y + r, -math.pi / 2),
                           (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, math.pi / 2),
                           (x + r, y + r, math.pi)]:
            for i in range(9):
                a = a0 + (math.pi / 2) * i / 8
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polygon(pts, color)
        if outline:
            self.outline_poly(pts, outline, width)
        return pts


def bezier(p0, p1, p2, p3, steps=28):
    pts = []
    for i in range(steps + 1):
        t = i / steps; u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def blob_pts(cx, cy, rx, ry, bumps=9, wobble=0.22, seed=1):
    r = random.Random(seed)
    phases = [r.uniform(0, 6.28) for _ in range(3)]
    pts = []
    for i in range(56):
        a = 2 * math.pi * i / 56
        f = 1 + wobble * 0.55 * math.sin(bumps * a + phases[0]) \
            + wobble * 0.3 * math.sin((bumps + 3) * a + phases[1])
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    return pts


def fluff(cv, cx, cy, rx, ry, seed=1, line=True):
    """One puff of cushion stuffing: shaded blob, white top, curly strokes."""
    wob = 0.22 if rx < 70 else 0.11
    pts = blob_pts(cx, cy, rx, ry, bumps=max(6, int(rx / 14)), wobble=wob, seed=seed)
    cv.polygon(pts, FLUFF_SHADE)
    top = blob_pts(cx - rx * 0.08, cy - ry * 0.22, rx * 0.86, ry * 0.78,
                   bumps=max(6, int(rx / 14)), wobble=wob, seed=seed + 7)
    cv.polygon(top, FLUFF)
    if line:
        cv.outline_poly(pts, FLUFF_LINE, 3)
    # a couple of curls inside
    for k in range(2):
        a = seed * 1.7 + k * 2.4
        x0 = cx + rx * 0.35 * math.cos(a); y0 = cy + ry * 0.3 * math.sin(a)
        cv.line(bezier((x0 - rx * 0.22, y0), (x0 - rx * 0.05, y0 - ry * 0.3),
                       (x0 + rx * 0.18, y0 - ry * 0.25), (x0 + rx * 0.24, y0 + ry * 0.08), 12),
                FLUFF_LINE, 2.5)


# Tiny vector alphabet for the speech bubble (unit box, y down).
GLYPHS = {
    'C': [[(0.85, 0.2), (0.55, 0.02), (0.2, 0.12), (0.05, 0.5),
           (0.2, 0.88), (0.55, 0.98), (0.85, 0.8)]],
    'U': [[(0.08, 0), (0.08, 0.72), (0.3, 0.98), (0.7, 0.98),
           (0.92, 0.72), (0.92, 0)]],
    'S': [[(0.85, 0.18), (0.5, 0.0), (0.15, 0.15), (0.15, 0.4),
           (0.5, 0.52), (0.85, 0.62), (0.85, 0.85), (0.5, 1.0), (0.12, 0.85)]],
    'H': [[(0.1, 0), (0.1, 1)], [(0.9, 0), (0.9, 1)], [(0.1, 0.5), (0.9, 0.5)]],
    'I': [[(0.5, 0), (0.5, 1)], [(0.2, 0), (0.8, 0)], [(0.2, 1), (0.8, 1)]],
    'O': [[(0.5, 0), (0.88, 0.15), (0.95, 0.5), (0.88, 0.85), (0.5, 1),
           (0.12, 0.85), (0.05, 0.5), (0.12, 0.15), (0.5, 0)]],
    'N': [[(0.1, 1), (0.1, 0), (0.9, 1), (0.9, 0)]],
    'W': [[(0.02, 0), (0.2, 1), (0.5, 0.35), (0.8, 1), (0.98, 0)]],
    'A': [[(0.05, 1), (0.5, 0), (0.95, 1)], [(0.28, 0.62), (0.72, 0.62)]],
    'T': [[(0.05, 0), (0.95, 0)], [(0.5, 0), (0.5, 1)]],
    '?': [[(0.2, 0.22), (0.45, 0.02), (0.78, 0.12), (0.82, 0.38),
           (0.55, 0.55), (0.52, 0.72)], [(0.52, 0.95), (0.53, 0.96)]],
    ' ': [],
}


def draw_text(cv, text, cx, cy, size, color=INK):
    adv = size * 0.78
    x = cx - adv * len(text) / 2
    for ch in text:
        for stroke in GLYPHS[ch]:
            pts = [(x + gx * size * 0.62, cy - size / 2 + gy * size)
                   for gx, gy in stroke]
            if len(pts) == 1:
                cv.circle(pts[0][0], pts[0][1], size * 0.09, color)
            else:
                cv.line(pts, color, size * 0.16)
        x += adv


def draw_scene(cv):
    # ---- room -------------------------------------------------------------
    cv.rect(0, 0, 1024, 712, WALL)
    for gx in range(40, 1024, 86):                      # wallpaper dots
        for gy in range(36, 690, 86):
            cv.circle(gx + (43 if (gy // 86) % 2 else 0), gy, 5, WALL_DOT)
    cv.rect(0, 692, 1024, 20, (232, 200, 152))          # skirting
    cv.rect(0, 712, 1024, 312, FLOOR)
    for i in range(9):                                  # floorboards
        y = 712 + i * 38
        cv.line([(0, y), (1024, y)], FLOOR_DARK, 3)
    for i in range(-4, 12):
        cv.line([(512 + i * 70, 712), (512 + i * 190, 1024)], FLOOR_DARK, 3)
    cv.ellipse(512, 918, 452, 104, RUG_EDGE)            # rug
    cv.ellipse(512, 918, 424, 90, RUG)
    for gx in range(150, 900, 74):
        for gy in (872, 918, 964):
            if ((gx - 512) / 400) ** 2 + ((gy - 918) / 82) ** 2 < 1:
                cv.circle(gx, gy, 6, RUG_DOT)

    # crooked picture frame, left
    frame = [(66, 96), (292, 66), (312, 252), (86, 282)]
    cv.polygon(frame, WOOD); cv.outline_poly(frame, INK, 6)
    inner = [(88, 116), (274, 90), (290, 232), (104, 258)]
    cv.polygon(inner, (168, 216, 232))
    cv.polygon([(104, 258), (170, 168), (226, 258)], GREEN)       # hills
    cv.polygon([(180, 252), (240, 178), (290, 232), (290, 252)], GREEN_DARK)
    cv.circle(238, 128, 24, LAMP); cv.outline_ellipse(238, 128, 24, 24, INK, 4)
    fluff(cv, 300, 78, 34, 22, seed=31)

    # floor lamp, right, shade knocked askew
    cv.line([(928, 700), (928, 330)], INK, 8)
    cv.ellipse(928, 706, 52, 12, WOOD); cv.outline_ellipse(928, 706, 52, 12, INK, 4)
    shade = [(862, 318), (986, 300), (1006, 428), (848, 438)]
    cv.polygon(shade, LAMP); cv.outline_poly(shade, INK, 6)
    cv.line([(848, 438), (1006, 428)], CUSHION, 10)
    fluff(cv, 966, 300, 36, 24, seed=32)

    # houseplant, left
    cv.polygon([(38, 640), (128, 640), (116, 724), (50, 724)], CUSHION)
    cv.outline_poly([(38, 640), (128, 640), (116, 724), (50, 724)], INK, 5)
    cv.rect(32, 622, 102, 24, CUSHION_DARK)
    for a, ln in [(-1.9, 120), (-1.3, 150), (-0.7, 128), (-2.4, 92), (-0.2, 96)]:
        tip = (83 + ln * math.cos(a), 622 + ln * math.sin(a))
        cv.line(bezier((83, 622), (83 + ln * 0.4 * math.cos(a + 0.4),
                                   622 + ln * 0.5 * math.sin(a + 0.4)),
                       (tip[0] - 18, tip[1] + 26), tip, 16), GREEN_DARK, 7)
        cv.ellipse(tip[0], tip[1], 26, 13, GREEN)
    fluff(cv, 128, 560, 30, 20, seed=33)

    # ---- sofa -------------------------------------------------------------
    cv.ellipse(512, 846, 430, 46, (140, 84, 40))        # floor shadow
    for lx in (168, 828):                               # legs
        cv.polygon([(lx, 800), (lx + 30, 800), (lx + 24, 852), (lx + 6, 852)], WOOD)
        cv.outline_poly([(lx, 800), (lx + 30, 800), (lx + 24, 852), (lx + 6, 852)], INK, 4)
    cv.rounded_rect(128, 322, 768, 372, 64, SOFA, INK, 7)          # backrest
    cv.rounded_rect(152, 346, 720, 150, 48, SOFA_LIGHT)            # back sheen
    for bx in (300, 512, 724):                                     # tuft buttons
        for by in (420, 520):
            cv.circle(bx, by, 9, SOFA_DARK)
    cv.line([(386, 340), (386, 690)], SOFA_DARK, 6)                # back seams
    cv.line([(638, 340), (638, 690)], SOFA_DARK, 6)

    # explosion starburst behind the dog
    burst = []
    for i in range(36):
        a = 2 * math.pi * i / 36
        r = 318 if i % 2 == 0 else 238
        burst.append((512 + r * math.cos(a), 520 + r * 0.82 * math.sin(a)))
    cv.polygon(burst, BURST)
    cv.outline_poly(burst, (232, 196, 110), 4)

    # intact seat cushions, left and right of the crime scene
    for x in (206, 648):
        cv.rounded_rect(x, 606, 196, 116, 30, CUSHION, INK, 6)
        cv.rounded_rect(x + 16, 620, 164, 40, 18, CUSHION_LIGHT)
        cv.circle(x + 98, 668, 10, CUSHION_DARK)

    # sofa arms and base front
    cv.rounded_rect(104, 472, 140, 330, 56, SOFA, INK, 7)
    cv.rounded_rect(780, 472, 140, 330, 56, SOFA, INK, 7)
    cv.ellipse(174, 506, 58, 40, SOFA_LIGHT)
    cv.ellipse(850, 506, 58, 40, SOFA_LIGHT)
    cv.rounded_rect(150, 716, 724, 96, 26, SOFA_DARK, INK, 6)

    # ---- the exploded cushion: torn flaps, springs, zipper ----------------
    flap_l = [(452, 640), (356, 586), (330, 668), (392, 700), (356, 756),
              (452, 742), (486, 690)]
    cv.polygon(flap_l, CUSHION); cv.outline_poly(flap_l, INK, 6)
    cv.polygon([(452, 652), (384, 618), (372, 676), (420, 700), (452, 716)], CREAM)
    flap_r = [(572, 640), (672, 580), (702, 664), (636, 698), (674, 758),
              (572, 744), (540, 690)]
    cv.polygon(flap_r, CUSHION); cv.outline_poly(flap_r, INK, 6)
    cv.polygon([(572, 652), (644, 614), (656, 674), (606, 700), (572, 716)], CREAM)
    for sx, sy, ph in [(352, 600, 0), (684, 592, 2)]:   # escaped springs
        pts = [(sx + 26 * math.sin(ph + t * 5.2), sy - t * 74) for t in
               [i / 40 for i in range(41)]]
        cv.line(pts, (110, 120, 130), 6)
    for i in range(9):                                  # zipper teeth
        cv.circle(448 + i * 16, 748 + 6 * math.sin(i), 5, (90, 90, 100))
    # flying fabric scrap and button, with motion trails
    scrap = [(238, 356), (316, 322), (338, 386), (282, 420), (244, 402)]
    cv.polygon(scrap, CUSHION); cv.outline_poly(scrap, INK, 5)
    cv.polygon([(262, 366), (306, 346), (316, 384), (282, 400)], CREAM)
    for k in range(3):
        cv.line(bezier((210 - k * 16, 430 + k * 22), (250, 414 + k * 22),
                       (286, 428 + k * 20), (322, 420 + k * 20), 14), INK, 4)
    cv.circle(742, 330, 17, CUSHION_DARK); cv.outline_ellipse(742, 330, 17, 17, INK, 4)
    for dx, dy in [(-6, -6), (6, -6), (-6, 6), (6, 6)]:
        cv.circle(742 + dx, 330 + dy, 3, INK)
    for k in range(3):
        cv.line(bezier((640 + k * 8, 392 + k * 24), (676, 372 + k * 24),
                       (700, 356 + k * 24), (724, 348 + k * 24), 14), INK, 4)

    # ---- fluff drift behind / around the dog ------------------------------
    mound = [(512, 726, 392, 138), (300, 700, 180, 96), (724, 700, 180, 96),
             (410, 648, 170, 84), (618, 648, 170, 84), (512, 664, 210, 96)]
    for i, (cx, cy, rx, ry) in enumerate(mound):
        fluff(cv, cx, cy, rx, ry, seed=40 + i)

    # the two torn halves of the cushion shell, splayed in front of him
    shell_l = [(176, 792), (220, 682), (322, 642), (398, 696), (362, 740),
               (414, 772), (366, 814), (404, 852), (268, 872), (190, 850)]
    cv.polygon(shell_l, CUSHION); cv.outline_poly(shell_l, INK, 6)
    cv.polygon([(226, 776), (266, 700), (340, 676), (374, 712), (340, 748),
                (374, 784), (300, 826), (240, 814)], CREAM)
    shell_r = [(848, 792), (804, 682), (702, 642), (626, 696), (662, 740),
               (610, 772), (658, 814), (620, 852), (756, 872), (834, 850)]
    cv.polygon(shell_r, CUSHION); cv.outline_poly(shell_r, INK, 6)
    cv.polygon([(798, 776), (758, 700), (684, 676), (650, 712), (684, 748),
                (650, 784), (724, 826), (784, 814)], CREAM)
    for sx, sy, ph in [(262, 660, 0), (762, 660, 2)]:   # springs sprung
        pts = [(sx + 24 * math.sin(ph + t * 5.2), sy - t * 88)
               for t in [i / 40 for i in range(41)]]
        cv.line(pts, (110, 120, 130), 6)
    cv.circle(262, 806, 13, CUSHION_DARK)               # surviving buttons
    cv.circle(762, 806, 13, CUSHION_DARK)

    # ---- the dog ----------------------------------------------------------
    # tail wagging out to the right, fluff on the tip
    tail = bezier((640, 726), (780, 760), (856, 680), (838, 584), 30)
    cv.line(tail, INK, 58)
    cv.line(tail, GOLD, 46)
    cv.line(tail[-8:], CREAM, 40)
    for off in (26, 52):                               # wag arcs
        cv.outline_ellipse(838, 584, 60 + off, 60 + off, INK, 5,
                           a0=-0.4, a1=1.1)
    fluff(cv, 842, 578, 40, 30, seed=51)

    # haunches
    for cx in (392, 632):
        cv.ellipse(cx, 700, 104, 112, GOLD)
        cv.outline_ellipse(cx, 700, 104, 112, INK, 6, a0=0.15 * math.pi,
                           a1=0.95 * math.pi)
        cv.ellipse(cx, 742, 66, 58, GOLD_DARK)
    # body / chest, planted proudly upright
    body = bezier((408, 760), (396, 560), (430, 470), (512, 452), 24) + \
        bezier((512, 452), (594, 470), (628, 560), (616, 760), 24)[1:]
    cv.polygon(body + [(616, 776), (408, 776)], GOLD)
    cv.outline_poly(body, INK, 6)
    chest = bezier((452, 772), (446, 600), (472, 500), (512, 486), 22) + \
        bezier((512, 486), (552, 500), (578, 600), (572, 772), 22)[1:]
    cv.polygon(chest + [(572, 780), (452, 780)], CREAM)
    for i in range(4):                                  # chest feathering
        y = 572 + i * 50
        cv.line(bezier((476, y), (494, y + 26), (530, y + 26), (548, y), 14),
                (232, 205, 165), 5)
    # planted front leg (viewer left)
    cv.rounded_rect(424, 612, 58, 168, 26, GOLD, INK, 6)
    cv.ellipse(453, 786, 52, 30, GOLD)
    cv.outline_ellipse(453, 786, 52, 30, INK, 6)
    for dx in (-24, 0, 24):
        cv.line([(453 + dx, 764), (453 + dx, 792)], INK, 4)
    # raised paw (viewer right): the universal sign for "not me"
    arm = bezier((600, 592), (690, 584), (736, 548), (744, 492), 20)
    cv.line(arm, INK, 62)
    cv.line(arm, GOLD, 50)
    cv.ellipse(748, 448, 48, 58, GOLD)
    cv.outline_ellipse(748, 448, 48, 58, INK, 6)
    cv.ellipse(748, 466, 25, 20, PINK)                  # paw pad
    for dx, dy in [(-31, -36), (-10, -48), (12, -48), (32, -34)]:
        cv.ellipse(748 + dx, 448 + dy, 10, 13, PINK)
    # hind paws poking out of the fluff
    for cx in (356, 668):
        cv.ellipse(cx, 806, 58, 30, GOLD)
        cv.outline_ellipse(cx, 806, 58, 30, INK, 6)
        for dx in (-26, 0, 26):
            cv.line([(cx + dx, 784), (cx + dx, 812)], INK, 4)

    # ears: long, darker, magnificently unbothered
    for side in (-1, 1):
        ear = bezier((512 + side * 104, 262), (512 + side * 196, 300),
                     (512 + side * 208, 440), (512 + side * 152, 516), 26) + \
            bezier((512 + side * 152, 516), (512 + side * 104, 470),
                   (512 + side * 96, 380), (512 + side * 104, 262), 26)[1:]
        cv.polygon(ear, GOLD_DARK)
        cv.outline_poly(ear, INK, 6)
        for k in range(3):                              # ear feathering
            x = 512 + side * (138 + k * 22)
            cv.line(bezier((x, 340 + k * 30), (x + side * 14, 430),
                           (x + side * 6, 468), (x - side * 8, 500), 16),
                    GOLD_DEEP, 5)
    # head, chin up
    cv.ellipse(512, 372, 156, 142, GOLD)
    cv.outline_ellipse(512, 372, 156, 142, INK, 7)
    cv.ellipse(512, 300, 118, 74, (244, 192, 96))       # forehead sheen
    # muzzle
    cv.ellipse(512, 452, 92, 66, CREAM)
    cv.outline_ellipse(512, 452, 92, 66, INK, 5, a0=0.05 * math.pi, a1=0.95 * math.pi)
    cv.ellipse(512, 418, 40, 29, NOSE)                  # nose
    cv.ellipse(498, 408, 13, 8, (120, 100, 92))
    cv.line([(512, 446), (512, 468)], INK, 5)
    # smug asymmetric smile: one side flat, one side curling up
    cv.line(bezier((512, 468), (478, 486), (448, 484), (436, 466), 18), INK, 7)
    cv.line(bezier((512, 468), (548, 492), (584, 488), (596, 458), 18), INK, 7)
    cv.ellipse(596, 456, 9, 9, INK)
    # eyes glancing sideways, lids half lowered: total innocence
    for cx in (448, 576):
        cv.ellipse(cx, 362, 31, 27, WHITE)
        cv.outline_ellipse(cx, 362, 31, 27, INK, 5)
        cv.circle(cx + 14, 366, 14, NOSE)               # pupils look away
        cv.circle(cx + 19, 360, 5, WHITE)
        cv.line(bezier((cx - 33, 356), (cx - 10, 340), (cx + 18, 340),
                       (cx + 34, 354), 14), INK, 8)     # heavy lowered lid
        cv.line(bezier((cx - 34, 306), (cx - 6, 288), (cx + 26, 290),
                       (cx + 38, 304), 14), GOLD_DEEP, 10)   # raised brow
    # blush of a dog who knows exactly what he did
    cv.ellipse(402, 430, 30, 17, PINK)
    cv.ellipse(622, 430, 30, 17, PINK)
    fluff(cv, 512, 222, 52, 34, seed=52)                # fluff hat, worn proudly
    fluff(cv, 724, 528, 30, 22, seed=53)                # fluff on raised wrist

    # ---- foreground fluff: drifts, spill, paw-print trail -----------------
    drifts = [(180, 852, 120, 44), (844, 852, 120, 44), (512, 866, 220, 52),
              (300, 918, 150, 46), (724, 918, 150, 46), (512, 950, 190, 44),
              (128, 760, 74, 40), (896, 760, 74, 40)]
    for i, (cx, cy, rx, ry) in enumerate(drifts):
        fluff(cv, cx, cy, rx, ry, seed=60 + i)
    # paw prints pressed into the spilled fluff, leading straight to him
    for (px, py, ang) in [(238, 962, 0.4), (322, 928, -0.3), (404, 962, 0.3),
                          (478, 922, -0.2)]:
        cv.ellipse(px, py, 17, 13, FLUFF_SHADE)
        for dx, dy in [(-18, -14), (-6, -20), (7, -20), (18, -13)]:
            cv.ellipse(px + dx, py + dy, 6, 8, FLUFF_SHADE)

    # scattered airborne puffs, deterministic
    spots = [(150, 420), (196, 300), (356, 210), (700, 196), (806, 470),
             (884, 560), (120, 580), (430, 150), (620, 120), (262, 520),
             (770, 640), (330, 640), (96, 360), (940, 660), (560, 96)]
    for i, (cx, cy) in enumerate(spots):
        r = 20 + (i * 13) % 26
        fluff(cv, cx, cy, r, r * 0.72, seed=80 + i)
    for i in range(46):                                 # loose wisps everywhere
        cx = rng.uniform(50, 974); cy = rng.uniform(90, 980)
        if 340 < cx < 690 and 190 < cy < 550:
            cx -= 300                                   # keep his face clear
        if cx > 590 and cy < 240:
            cy += 300                                   # keep the bubble clear
        r = rng.uniform(7, 16)
        fluff(cv, cx, cy, r, r * 0.7, seed=200 + i, line=False)

    # ---- speech bubble -----------------------------------------------------
    bubble = [(618, 58), (972, 58), (972, 216), (618, 216)]
    tail_pts = [(700, 216), (640, 300), (776, 216)]
    cv.polygon(tail_pts, WHITE)
    cv.line([(700, 216), (640, 300)], INK, 6)
    cv.line([(640, 300), (776, 216)], INK, 6)
    cv.rounded_rect(596, 52, 384, 164, 44, WHITE, INK, 7)
    draw_text(cv, "CUSHION?", 788, 104, 50)
    draw_text(cv, "WHAT CUSHION?", 788, 168, 35)


def write_png(cv, path):
    # box downsample 2048 -> 1024
    src = cv.px
    raw = bytearray()
    for y in range(1024):
        raw.append(0)                                   # filter: none
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        for x in range(1024):
            i0 = r0 + x * 6; i1 = r1 + x * 6
            raw.append((src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2)
            raw.append((src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2)
            raw.append((src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    cv = Canvas()
    draw_scene(cv)
    size = write_png(cv, out)
    print(f"wrote {out}: 1024x1024 PNG, {size} bytes")


if __name__ == "__main__":
    main()
