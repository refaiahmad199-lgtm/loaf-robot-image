#!/usr/bin/env python3
"""A proud little kitchen robot, a flour sack, and a loaf that is winning.

Pure-stdlib deterministic renderer.  The scene is drawn with scanline
shapes at 2x and box-downsampled to a 1024x1024 PNG, which gives smooth
edges without any imaging library.
"""
import math
import os
import random
import struct
import zlib

S = 2                 # supersampling factor
W = 1024 * S
H = 1024 * S
OUT = 1024

# Warm kitchen palette.
INK = (74, 44, 26)
WALL_TOP = (250, 222, 170)
WALL_BOT = (238, 190, 128)
TILE = (246, 226, 183)
TILE_LINE = (222, 186, 138)
WOOD = (146, 86, 47)
WOOD_D = (112, 62, 34)
WOOD_L = (184, 118, 66)
TEAL = (38, 139, 132)
TEAL_D = (24, 98, 96)
TEAL_L = (92, 188, 176)
CREAM = (255, 241, 214)
CREAM_D = (238, 211, 168)
APRON = (255, 248, 232)
APRON_D = (232, 214, 182)
RED = (196, 72, 58)
RED_D = (154, 50, 42)
AMBER = (255, 176, 48)
AMBER_L = (255, 214, 110)
CRUST = (201, 121, 45)
CRUST_D = (151, 82, 28)
CRUST_L = (232, 164, 82)
FLOUR = (255, 252, 244)
PINK = (244, 150, 138)
SACK = (222, 190, 142)
SACK_D = (188, 152, 104)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(col, f):
    return tuple(clamp(c * f) for c in col)


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    # -- low level scanline fills (design coords, scaled internally) --
    def _row(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = (x1 - x0 + 1) * 3
        self.buf[i:i + n] = bytes(col) * (x1 - x0 + 1)

    def _row_alpha(self, y, x0, x1, col, a):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        buf = self.buf
        ia = 255 - a
        r, g, b = col
        i = (y * W + x0) * 3
        for _ in range(x0, x1 + 1):
            buf[i] = (r * a + buf[i] * ia) // 255
            buf[i + 1] = (g * a + buf[i + 1] * ia) // 255
            buf[i + 2] = (b * a + buf[i + 2] * ia) // 255
            i += 3

    def rect(self, x, y, w, h, col):
        x0, y0 = int(x * S), int(y * S)
        x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
        seg = bytes(col) * max(0, x1 - x0 + 1)
        for yy in range(max(0, y0), min(H, y1 + 1)):
            i = (yy * W + max(0, x0)) * 3
            self.buf[i:i + len(seg)] = seg

    def vgrad(self, x, y, w, h, top, bot):
        for yy in range(int(y), int(y + h)):
            self.rect(x, yy, w, 1.02, mix(top, bot, (yy - y) / max(1, h)))

    def ellipse(self, cx, cy, rx, ry, col, sh=0.0, alpha=255):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(max(0, y0), min(H, y1 + 1)):
            dy = (yy - cy) / ry
            if dy < -1 or dy > 1:
                continue
            dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            x0, x1 = int(cx - dx), int(cx + dx)
            if alpha < 255:
                self._row_alpha(yy, x0, x1, col, alpha)
            elif sh:
                n = 26
                span = max(1, x1 - x0)
                for k in range(n):
                    sx0 = x0 + span * k // n
                    sx1 = x0 + span * (k + 1) // n - 1
                    nx = ((sx0 + sx1) / 2 - cx) / rx
                    f = 1.0 + sh * (-nx * 0.75 - dy * 0.30)
                    self._row(yy, sx0, sx1, shade(col, f))
            else:
                self._row(yy, x0, x1, col)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, sh=0.0, alpha=255):
        a = math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        A = (c / rx) ** 2 + (s / ry) ** 2
        reach = math.sqrt(rx * rx + ry * ry)
        for yy in range(int((cy - reach) * S), int((cy + reach) * S) + 1):
            if yy < 0 or yy >= H:
                continue
            Y = yy / S - cy
            B = 2 * Y * c * s * (1.0 / rx ** 2 - 1.0 / ry ** 2)
            C = Y * Y * ((s / rx) ** 2 + (c / ry) ** 2) - 1.0
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = int((cx + (-B - root) / (2 * A)) * S)
            x1 = int((cx + (-B + root) / (2 * A)) * S)
            if alpha < 255:
                self._row_alpha(yy, x0, x1, col, alpha)
            elif sh:
                n = 30
                span = max(1, x1 - x0)
                for k in range(n):
                    sx0 = x0 + span * k // n
                    sx1 = x0 + span * (k + 1) // n - 1
                    X = (sx0 + sx1) / 2 / S - cx
                    u = (c * X + s * Y) / rx
                    v = (-s * X + c * Y) / ry
                    f = 1.0 + sh * (-u * 0.45 - v * 0.75)
                    self._row(yy, sx0, sx1, shade(col, f))
            else:
                self._row(yy, x0, x1, col)

    def polygon(self, pts, col, alpha=255, top=None, bot=None):
        ys = [p[1] for p in pts]
        y_lo, y_hi = min(ys), max(ys)
        for yy in range(int(y_lo * S), int(y_hi * S) + 1):
            if yy < 0 or yy >= H:
                continue
            y = yy / S
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            c = col
            if top is not None:
                c = mix(top, bot, (y - y_lo) / max(1.0, y_hi - y_lo))
            for i in range(0, len(xs) - 1, 2):
                x0, x1 = int(xs[i] * S), int(xs[i + 1] * S)
                if alpha < 255:
                    self._row_alpha(yy, x0, x1, c, alpha)
                else:
                    self._row(yy, x0, x1, c)

    def capsule(self, x1, y1, x2, y2, r, col, alpha=255):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        px, py = -dy / ln * r, dx / ln * r
        self.polygon([(x1 + px, y1 + py), (x2 + px, y2 + py),
                      (x2 - px, y2 - py), (x1 - px, y1 - py)], col, alpha)
        self.ellipse(x1, y1, r, r, col, alpha=alpha)
        self.ellipse(x2, y2, r, r, col, alpha=alpha)

    def polyline(self, pts, r, col, alpha=255):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0],
                         pts[i + 1][1], r, col, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, r, col, alpha=255):
        steps = max(8, int(abs(a1 - a0) / 6))
        pts = []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.polyline(pts, r, col, alpha)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, r, h - 2 * r, col)
        self.rect(x + w - r, y + r, r, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, col)

    def sparkle(self, cx, cy, r, col=AMBER_L):
        self.polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
                      (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
                      (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
                      (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], col)


def outlined_ellipse(cv, cx, cy, rx, ry, col, sh=0.16, ow=5):
    cv.ellipse(cx, cy, rx + ow, ry + ow, INK)
    cv.ellipse(cx, cy, rx, ry, col, sh=sh)


def draw_background(cv):
    cv.vgrad(0, 0, 1024, 790, WALL_TOP, WALL_BOT)
    # Subtle kitchen tiles behind the counter.
    for ty in range(470, 760, 58):
        for tx in range(-30, 1024, 116):
            off = 58 if (ty // 58) % 2 else 0
            cv.rrect(tx + off, ty, 108, 50, 7, TILE)
    for ty in range(470, 790, 58):
        cv.rect(0, ty, 1024, 3, TILE_LINE)
    # Window, morning light, curtains.
    cv.rrect(52, 64, 300, 386, 26, INK)
    cv.rrect(64, 76, 276, 362, 20, (255, 232, 172))
    cv.ellipse(150, 168, 52, 52, (255, 205, 92))
    cv.ellipse(150, 168, 38, 38, (255, 226, 130))
    cv.polygon([(64, 438), (64, 330), (170, 272), (268, 342),
                (340, 300), (340, 438)], (168, 196, 128))
    cv.polygon([(64, 438), (64, 386), (190, 330), (340, 392),
                (340, 438)], (132, 172, 104))
    cv.rect(194, 76, 14, 362, WOOD_D)
    cv.rect(64, 244, 276, 14, WOOD_D)
    for side, x in ((0, 52), (1, 286)):
        cv.polygon([(x, 58), (x + 66, 58), (x + 48, 250),
                    (x + 62, 438), (x + 8, 438), (x + 22, 240)], RED)
        for i in range(4):
            cv.capsule(x + 16 + i * 13, 72, x + 24 + i * 10, 420, 3, RED_D)
        cv.ellipse(x + 34, 250, 30, 15, AMBER)
    cv.rect(38, 438, 328, 22, WOOD)
    cv.rect(38, 438, 328, 6, WOOD_L)
    # Little plant on the sill.
    cv.polygon([(292, 438), (302, 398), (344, 398), (354, 438)], RED_D)
    for dx, dy, ang in ((-24, -34, -35), (0, -48, 0), (24, -34, 35),
                        (-12, -22, -18), (14, -22, 18)):
        cv.rot_ellipse(323 + dx, 398 + dy, 12, 30, ang, (82, 150, 86), sh=0.15)
    # Shelves with jars and bowls (right, kept quiet).
    for sy, items in ((168, 3), (318, 2)):
        cv.rect(690, sy, 300, 16, WOOD_D)
        cv.rect(690, sy, 300, 5, WOOD_L)
        cv.polygon([(716, sy + 16), (716, sy + 48), (748, sy + 16)], WOOD_D)
        cv.polygon([(958, sy + 16), (958, sy + 48), (926, sy + 16)], WOOD_D)
    jar_cols = [(214, 112, 74), (112, 168, 160), (232, 178, 84)]
    for i, col in enumerate(jar_cols):
        x = 716 + i * 92
        cv.rrect(x, 96, 64, 72, 12, INK)
        cv.rrect(x + 5, 101, 54, 62, 9, col)
        cv.rect(x + 2, 84, 60, 16, WOOD_D)
        cv.ellipse(x + 32, 132, 17, 20, CREAM, alpha=190)
        cv.capsule(x + 15, 110, x + 15, 150, 4, FLOUR, alpha=150)
    for i, col in enumerate(((196, 72, 58), (84, 140, 170))):
        x = 736 + i * 128
        cv.polygon([(x, 278), (x + 96, 278), (x + 80, 318), (x + 16, 318)], INK)
        cv.polygon([(x + 6, 282), (x + 90, 282), (x + 76, 314), (x + 20, 314)], col)
        cv.ellipse(x + 48, 282, 42, 9, CREAM)
    # Hanging whisk + ladle: teardrop wire loops, clearly a whisk.
    cv.capsule(912, 388, 912, 438, 7, INK)
    cv.capsule(912, 388, 912, 438, 4, WOOD_D)
    for rx in (13, 24, 34):
        cv.arc(912, 486, rx, 50, 0, 360, 2.8, (150, 154, 158))
    cv.capsule(912, 436, 912, 452, 5, (150, 154, 158))
    cv.capsule(968, 388, 968, 452, 6, INK)
    cv.capsule(968, 388, 968, 452, 3.5, (170, 174, 178))
    cv.ellipse(968, 480, 27, 31, INK)
    cv.ellipse(968, 480, 21, 25, (196, 200, 204))
    cv.ellipse(960, 470, 8, 11, FLOUR, alpha=170)
    # Counter: a deep surface the props can stand on, then plank front.
    cv.polygon([(0, 742), (1024, 742), (1024, 884), (0, 884)],
               WOOD_L, top=(210, 146, 88), bot=(172, 108, 60))
    cv.rect(0, 884, 1024, 140, WOOD)
    for x in range(0, 1024, 128):
        cv.rect(x, 884, 4, 140, WOOD_D)
    cv.rect(0, 884, 1024, 8, WOOD_D)
    for i in range(30):
        y = 762 + (i * 37) % 104
        x = (i * 173) % 940
        cv.capsule(x, y, x + 70 + (i % 4) * 22, y, 2, (150, 92, 50), alpha=120)
    # Soft window light falling across the room.
    cv.polygon([(90, 120), (330, 90), (760, 760), (300, 790)],
               (255, 236, 180), alpha=34)


def draw_props(cv):
    # Bowl of dough, left foreground.
    cv.ellipse(150, 884, 128, 24, (90, 52, 30), alpha=90)
    cv.polygon([(38, 806), (262, 806), (226, 888), (74, 888)], INK)
    cv.polygon([(48, 812), (252, 812), (220, 880), (80, 880)], (84, 140, 170))
    cv.ellipse(150, 810, 104, 25, INK)
    cv.ellipse(150, 808, 97, 21, (240, 216, 170))
    cv.ellipse(112, 800, 42, 17, (250, 230, 188))
    cv.ellipse(188, 802, 36, 14, (246, 224, 178))
    for x in (86, 128, 172, 212):
        cv.ellipse(x, 850, 13, 13, CREAM, alpha=210)
    cv.capsule(66, 826, 96, 872, 5, FLOUR, alpha=130)
    # Rolling pin in the near-left foreground, clear of the shoes.
    cv.capsule(118, 962, 306, 940, 24, INK)
    cv.capsule(118, 962, 306, 940, 19, (214, 164, 104))
    cv.capsule(128, 954, 296, 934, 6, (240, 198, 140))
    cv.capsule(72, 968, 120, 962, 11, INK)
    cv.capsule(304, 940, 352, 934, 11, INK)
    cv.capsule(74, 966, 118, 961, 7, RED)
    cv.capsule(306, 939, 350, 933, 7, RED)
    for x, y in ((160, 950), (218, 944), (268, 940)):
        cv.ellipse(x, y, 24, 7, FLOUR, alpha=165)
    # The flour sack that started all this, right foreground.
    cv.ellipse(862, 908, 132, 25, (90, 52, 30), alpha=95)
    sack = [(776, 690), (816, 650), (906, 646), (950, 692),
            (962, 884), (928, 908), (796, 908), (764, 880)]
    cv.polygon([(x + (8 if x > 862 else -8), y + (6 if y > 780 else -6))
                for x, y in sack], INK)
    cv.polygon(sack, SACK, top=(236, 206, 158), bot=(202, 164, 112))
    cv.polygon([(776, 690), (816, 650), (906, 646), (950, 692),
                (918, 716), (862, 692), (806, 718)], SACK_D)
    cv.ellipse(862, 682, 66, 24, FLOUR)
    cv.ellipse(862, 676, 48, 17, (255, 255, 250))
    cv.rrect(798, 742, 128, 92, 12, CREAM)
    cv.rrect(798, 742, 128, 92, 12, CREAM)
    for i in range(5):  # stitched label border
        cv.capsule(806 + i * 26, 750, 820 + i * 26, 750, 2, RED_D)
        cv.capsule(806 + i * 26, 826, 820 + i * 26, 826, 2, RED_D)
    # FLOUR, hand-lettered with strokes.
    letters = {
        'F': [((0, 0), (0, 34)), ((0, 0), (20, 0)), ((0, 16), (16, 16))],
        'L': [((0, 0), (0, 34)), ((0, 34), (19, 34))],
        'O': [((10, 0), (20, 8)), ((20, 8), (20, 26)), ((20, 26), (10, 34)),
              ((10, 34), (0, 26)), ((0, 26), (0, 8)), ((0, 8), (10, 0))],
        'U': [((0, 0), (0, 26)), ((0, 26), (10, 34)), ((10, 34), (20, 26)),
              ((20, 26), (20, 0))],
        'R': [((0, 0), (0, 34)), ((0, 0), (16, 0)), ((16, 0), (20, 9)),
              ((20, 9), (16, 17)), ((16, 17), (0, 17)), ((11, 17), (20, 34))],
    }
    for i, ch in enumerate("FLOUR"):
        ox = 812 + i * 23
        for (x1, y1), (x2, y2) in letters[ch]:
            cv.capsule(ox + x1 * 0.82, 766 + y1, ox + x2 * 0.82, 766 + y2, 3, RED_D)
    # Spilled flour + scoop in front of the sack.
    cv.ellipse(838, 916, 150, 30, FLOUR, alpha=225)
    cv.ellipse(760, 904, 70, 20, FLOUR, alpha=210)
    cv.ellipse(930, 922, 76, 18, FLOUR, alpha=200)
    cv.capsule(884, 896, 952, 862, 9, INK)
    cv.capsule(884, 896, 952, 862, 5.5, (196, 200, 204))
    cv.ellipse(868, 902, 34, 16, INK)
    cv.ellipse(868, 900, 28, 12, FLOUR)


def draw_robot(cv):
    # Ground shadow + braced, slightly sliding feet.
    cv.ellipse(478, 908, 252, 34, (90, 52, 30), alpha=105)
    cv.ellipse(478, 900, 190, 34, FLOUR, alpha=120)
    # Legs (bent with effort) and big shoes.
    for hip, knee, ankle in (((408, 812), (372, 862), (352, 892)),
                             ((552, 812), (600, 856), (640, 886))):
        cv.polyline([hip, knee, ankle], 27, INK)
        cv.polyline([hip, knee, ankle], 20, TEAL_D)
        cv.ellipse(knee[0], knee[1], 21, 21, TEAL_L)
        cv.ellipse(knee[0], knee[1], 9, 9, AMBER)
    for cx, cy, ang in ((330, 902, -6), (662, 894, 8)):
        cv.rot_ellipse(cx, cy, 66, 27, ang, INK)
        cv.rot_ellipse(cx, cy - 4, 60, 23, ang, RED, sh=0.18)
        cv.rot_ellipse(cx - 18, cy - 12, 30, 9, ang, FLOUR, alpha=170)
    # Skid marks in the flour from the right shoe.
    for i in range(3):
        cv.arc(660, 920, 58 + i * 16, 13 + i * 4, 8, 74, 3, FLOUR, alpha=190)
    # Body.
    outlined_ellipse(cv, 480, 676, 196, 204, TEAL, sh=0.20, ow=6)
    cv.ellipse(480, 700, 150, 158, TEAL_L, alpha=70)
    for x, y in ((330, 610), (630, 610), (344, 760), (616, 760)):
        cv.ellipse(x, y, 8, 8, TEAL_D)
        cv.ellipse(x - 2, y - 2, 3, 3, CREAM)
    # Arms raised, segmented, straining.  Drawn before apron/head so
    # shoulders tuck behind the body; hands are redrawn over the loaf.
    arms = [((322, 626), (238, 478), (302, 306)),
            ((638, 626), (736, 492), (694, 340))]
    for sh_, el, ha in arms:
        cv.polyline([sh_, el, ha], 34, INK)
        cv.polyline([sh_, el, ha], 26, TEAL)
        cv.polyline([(sh_[0] - 7, sh_[1] - 6), (el[0] - 7, el[1] - 6),
                     (ha[0] - 6, ha[1] - 5)], 8, TEAL_L)
        cv.ellipse(el[0], el[1], 30, 30, INK)
        cv.ellipse(el[0], el[1], 24, 24, TEAL_D)
        cv.ellipse(el[0], el[1], 10, 10, AMBER)
        cv.ellipse(sh_[0], sh_[1], 40, 40, INK)
        cv.ellipse(sh_[0], sh_[1], 33, 33, TEAL_D)
        cv.ellipse(sh_[0] - 10, sh_[1] - 11, 11, 8, TEAL_L)
    # Apron: flour-dusted, red trim, pocket, bow.
    apron = [(386, 548), (574, 548), (624, 700), (612, 848),
             (348, 848), (336, 700)]
    cv.polygon([(x + (7 if x > 480 else -7), y + (6 if y > 700 else -5))
                for x, y in apron], INK)
    cv.polygon(apron, APRON, top=(255, 250, 238), bot=APRON_D)
    cv.capsule(410, 552, 438, 500, 13, INK)
    cv.capsule(550, 552, 522, 500, 13, INK)
    cv.capsule(410, 552, 438, 500, 8, APRON)
    cv.capsule(550, 552, 522, 500, 8, APRON)
    cv.polyline([(352, 700), (348, 842), (612, 842), (608, 700)], 6, RED)
    cv.capsule(386, 556, 574, 556, 7, RED)
    cv.rrect(416, 722, 128, 96, 14, INK)
    cv.rrect(423, 729, 114, 82, 10, (250, 238, 214))
    cv.polyline([(423, 742), (537, 742)], 4, RED)
    # Wooden spoon peeking from the pocket.
    cv.capsule(508, 738, 540, 678, 8, INK)
    cv.capsule(508, 738, 540, 678, 5, (176, 118, 66))
    cv.rot_ellipse(548, 660, 17, 26, 24, INK)
    cv.rot_ellipse(548, 660, 12, 20, 24, (196, 140, 84), sh=0.15)
    cv.rot_ellipse(548, 660, 7, 13, 24, (164, 108, 56))
    # Apron bow at the side: two outlined loops and ribbon tails.
    cv.rot_ellipse(634, 700, 32, 17, -30, INK)
    cv.rot_ellipse(634, 700, 26, 12, -30, RED, sh=0.15)
    cv.rot_ellipse(634, 736, 32, 17, 30, INK)
    cv.rot_ellipse(634, 736, 26, 12, 30, RED_D, sh=0.15)
    cv.polygon([(618, 728), (606, 778), (628, 766), (640, 782), (640, 730)], RED_D)
    cv.ellipse(616, 718, 13, 13, INK)
    cv.ellipse(616, 718, 9, 9, RED)
    # Flour all over the apron: soft smears (not bubbles), speckles,
    # and one clear handprint where it wiped itself down.
    for x, y, rx, ry in ((402, 624, 40, 18), (556, 650, 34, 15),
                         (446, 694, 48, 15), (390, 792, 36, 14),
                         (578, 808, 32, 13), (480, 602, 30, 11)):
        cv.ellipse(x, y, rx, ry, FLOUR, alpha=130)
        cv.ellipse(x - rx // 3, y - 3, rx // 2, ry // 2, FLOUR, alpha=120)
    cv.ellipse(452, 768, 24, 28, FLOUR, alpha=225)
    for dx, dy in ((-26, -34), (-9, -44), (9, -44), (26, -32), (36, -8)):
        cv.capsule(452 + dx * 0.4, 752, 452 + dx, 752 + dy + 18, 7, FLOUR, alpha=225)
    rng = random.Random(7)
    for _ in range(90):
        x, y = rng.uniform(356, 606), rng.uniform(566, 838)
        r = rng.uniform(1.6, 4.6)
        cv.ellipse(x, y, r, r, FLOUR, alpha=rng.randint(120, 235))
    # Neck + head.
    cv.rrect(442, 512, 76, 46, 12, TEAL_D)
    for i in range(3):
        cv.rect(442, 522 + i * 12, 76, 4, INK)
    # Ear knobs + antenna with a star light.
    for cx in (292, 668):
        cv.ellipse(cx, 452, 34, 42, INK)
        cv.ellipse(cx, 452, 27, 35, AMBER, sh=0.18)
        cv.ellipse(cx, 452, 12, 16, RED_D)
    outlined_ellipse(cv, 480, 446, 188, 158, CREAM, sh=0.14, ow=6)
    # Teal helmet cap: a band following the head's own curve, ending
    # above the brows -- no straight bar across the forehead.
    cv.arc(480, 446, 182, 152, 188, 352, 26, TEAL)
    cv.arc(480, 446, 190, 160, 200, 340, 5, INK)
    cv.arc(480, 446, 172, 142, 205, 320, 9, TEAL_L)
    for x, y in ((352, 352), (480, 318), (608, 352)):
        cv.ellipse(x, y, 9, 9, INK)
        cv.ellipse(x, y, 6, 6, AMBER)
    # (No chef hat: the loaf is its hat now, and the silhouette stays
    # readable at a glance.)
    # Face: one round determined eye, one glowing proud squint.
    cv.ellipse(404, 462, 42, 50, INK)
    cv.ellipse(404, 462, 35, 43, AMBER, sh=0.10)
    cv.ellipse(404, 446, 17, 23, (52, 34, 22))       # pupil looks up
    cv.ellipse(396, 436, 7, 10, FLOUR)
    cv.ellipse(416, 470, 5, 7, AMBER_L)
    cv.rot_ellipse(560, 466, 46, 20, -8, INK)          # squint outline
    cv.rot_ellipse(560, 466, 39, 14, -8, AMBER, sh=0.05)
    cv.rot_ellipse(560, 463, 24, 7, -8, AMBER_L)
    cv.capsule(516, 452, 604, 440, 8, INK)             # proud eyelid line
    cv.arc(404, 404, 46, 30, 205, 330, 8, INK)         # raised brow
    cv.arc(560, 410, 48, 28, 215, 345, 8, INK)
    cv.ellipse(480, 502, 13, 9, (232, 150, 96))        # nose
    cv.ellipse(476, 499, 5, 3.5, FLOUR, alpha=200)
    # Determined grin with one tooth, cheeks, flour on the face.
    cv.arc(480, 522, 52, 40, 18, 162, 9, INK)
    cv.polygon([(448, 548), (512, 548), (496, 578), (464, 578)], (120, 52, 44))
    cv.rrect(462, 546, 34, 20, 5, FLOUR)
    cv.ellipse(348, 524, 34, 20, PINK, alpha=165)
    cv.ellipse(614, 524, 34, 20, PINK, alpha=165)
    # Flour smears on the face, kept clear of both eyes.
    for x, y, rx, ry in ((344, 500, 30, 15), (452, 592, 38, 12),
                         (548, 562, 24, 11), (628, 486, 24, 13)):
        cv.ellipse(x, y, rx, ry, FLOUR, alpha=150)
        cv.ellipse(x - 8, y - 4, rx // 2, ry // 2, FLOUR, alpha=130)
    for _ in range(52):
        x, y = rng.uniform(318, 644), rng.uniform(360, 590)
        if (x - 480) ** 2 / 188 ** 2 + (y - 446) ** 2 / 158 ** 2 < 0.92:
            r = rng.uniform(1.5, 4.0)
            cv.ellipse(x, y, r, r, FLOUR, alpha=rng.randint(110, 230))
    # Effort is in the braced feet, bent arms and that squint; no
    # sweat-drop icon competing with the arm joints.


def draw_loaf(cv):
    # The slide is told by the tilt, the dipping right hand, falling
    # crumbs and the skid marks below -- no speed lines over the shelf.
    # The loaf itself, tilted, right side dipping as it slips.
    cv.rot_ellipse(502, 196, 272, 124, 13, INK)
    cv.rot_ellipse(502, 190, 264, 117, 13, CRUST, sh=0.34)
    cv.rot_ellipse(470, 150, 210, 76, 13, CRUST_L, alpha=95)
    cv.rot_ellipse(520, 248, 220, 58, 13, CRUST_D, alpha=110)
    # Flour dusting across the crust: matte patches, not gloss.
    for x, y, rx, ry in ((360, 128, 62, 19), (520, 108, 76, 20),
                         (660, 150, 54, 17), (452, 168, 46, 14)):
        cv.rot_ellipse(x, y, rx, ry, 13, FLOUR, alpha=120)
        cv.rot_ellipse(x - 16, y - 4, rx // 2, ry // 2, 13, FLOUR, alpha=105)
    # Three scored slashes opening pale and soft.
    for cx, cy in ((352, 156), (502, 128), (648, 168)):
        cv.rot_ellipse(cx, cy, 74, 25, 34, CRUST_D)
        cv.rot_ellipse(cx, cy - 3, 66, 19, 34, (250, 226, 176))
        cv.rot_ellipse(cx - 8, cy - 8, 40, 9, 34, (255, 242, 204))
    # Crackle lines.
    rng = random.Random(11)
    for _ in range(16):
        x, y = rng.uniform(292, 716), rng.uniform(104, 268)
        if ((x - 502) / 250) ** 2 + ((y - 190) / 104) ** 2 < 0.9:
            cv.capsule(x, y, x + rng.uniform(14, 34), y + rng.uniform(-6, 10),
                       2.4, CRUST_D, alpha=150)
    # Hands gripping from underneath, fingers curling over the crust.
    for hx, hy, flip in ((302, 306, 1), (694, 340, -1)):
        cv.ellipse(hx, hy, 42, 36, INK)
        cv.ellipse(hx, hy, 35, 29, TEAL, sh=0.18)
        for i in range(4):
            fx = hx + flip * (-30 + i * 20)
            cv.capsule(fx, hy - 8, fx + flip * 6, hy - 52 - (i % 2) * 8, 11, INK)
            cv.capsule(fx, hy - 8, fx + flip * 6, hy - 52 - (i % 2) * 8, 7.5, TEAL_L)
        cv.ellipse(hx - 12, hy - 10, 15, 8, FLOUR, alpha=130)
    # Falling crumbs and flour puffs where fingers slip.
    for x, y, r in ((716, 386, 9), (748, 430, 7), (690, 452, 6),
                    (330, 372, 7), (282, 420, 6), (770, 330, 8)):
        cv.ellipse(x, y, r + 2, r + 2, INK)
        cv.ellipse(x, y, r, r, CRUST_L)
    for x, y, r in ((706, 322, 30), (318, 292, 24), (752, 392, 20)):
        cv.ellipse(x, y, r, r * 0.66, FLOUR, alpha=185)
    cv.sparkle(238, 168, 30)
    cv.sparkle(806, 128, 24)
    cv.sparkle(726, 84, 17)


def draw_air(cv):
    rng = random.Random(23)
    for _ in range(170):
        x, y = rng.uniform(24, 1000), rng.uniform(40, 920)
        r = rng.uniform(1.4, 4.8)
        cv.ellipse(x, y, r, r, FLOUR, alpha=rng.randint(70, 205))
    for x, y, r in ((212, 560, 34), (792, 540, 28), (640, 640, 22),
                    (330, 700, 24), (880, 700, 20)):
        cv.ellipse(x, y, r, r * 0.62, FLOUR, alpha=110)
        cv.ellipse(x + r * 0.7, y + 6, r * 0.7, r * 0.45, FLOUR, alpha=90)


def render():
    cv = Canvas()
    draw_background(cv)
    draw_props(cv)
    draw_robot(cv)
    draw_loaf(cv)
    draw_air(cv)
    # Box downsample 2048 -> 1024.
    src, out = cv.buf, bytearray(OUT * OUT * 3)
    stride = W * 3
    for oy in range(OUT):
        b0 = oy * 2 * stride
        b1 = b0 + stride
        o = oy * OUT * 3
        for ox in range(OUT):
            i0 = b0 + ox * 6
            i1 = b1 + ox * 6
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4] + 2) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5] + 2) >> 2
            o += 3
    return out


def write_png(path, rgb):
    raw = bytearray()
    row = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), render())


if __name__ == "__main__":
    main()
