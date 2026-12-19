"""Built-in procedural illustrator (no API needed).

Draws original, logo-free flat illustrations with cairo for each storyboard motif. It is a real
engine — not a placeholder — but intentionally stylised. When an image API is configured, the
pipeline uses AI images instead and keeps these as fallbacks.

Canvas is 1296x2304 (1.2x the 1080x1920 output) so the camera can push/pan without edges.
"""
from __future__ import annotations

import math
import random

import cairocffi as cairo
import numpy as np

W, H = 1296, 2304
FONT_DISPLAY = "Anton"
FONT_SANS = "Montserrat"
FONT_LCD = "Anonymous Pro"

PALETTES = {
    "dusk": [(0.06, 0.05, 0.17), (0.40, 0.13, 0.34), (0.97, 0.55, 0.30)],
    "night": [(0.02, 0.03, 0.09), (0.09, 0.11, 0.28), (0.27, 0.18, 0.44)],
    "golden": [(0.22, 0.10, 0.20), (0.78, 0.38, 0.24), (1.00, 0.80, 0.46)],
    "teal": [(0.02, 0.09, 0.13), (0.05, 0.29, 0.34), (0.86, 0.60, 0.36)],
    "monsoon": [(0.05, 0.09, 0.13), (0.17, 0.27, 0.33), (0.47, 0.56, 0.56)],
    "plum": [(0.08, 0.03, 0.12), (0.30, 0.08, 0.30), (0.85, 0.35, 0.45)],
}
LCD = (0.62, 0.71, 0.45)
LCD_INK = (0.10, 0.17, 0.08)


def hex_rgb(h: str, default=(0.2, 0.3, 0.5)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except Exception:  # noqa: BLE001
        return default


def shade(c, k):
    return tuple(max(0.0, min(1.0, v * k)) for v in c)


# ------------------------------------------------------------------ primitives
def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def vgrad(y0, y1, stops):
    g = cairo.LinearGradient(0, y0, 0, y1)
    for off, col in stops:
        (g.add_color_stop_rgba if len(col) == 4 else g.add_color_stop_rgb)(off, *col)
    return g


def text(ctx, s, cx, cy, size, family=FONT_SANS, bold=True, color=(1, 1, 1), align="center", alpha=1.0):
    ctx.select_font_face(family, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    xb, yb, w, h, _, _ = ctx.text_extents(s)
    x = cx - (w / 2 + xb) if align == "center" else cx - xb if align == "left" else cx - (w + xb)
    ctx.move_to(x, cy - (h / 2 + yb))
    ctx.set_source_rgba(*color, alpha)
    ctx.show_text(s)
    return w


def soft_shadow(ctx, x, y, w, h, r, spread=40, alpha=0.35):
    for i in range(8, 0, -1):
        k = i / 8
        rrect(ctx, x - spread * k * 0.5, y + spread * k * 0.6, w + spread * k, h + spread * k, r + spread * k)
        ctx.set_source_rgba(0, 0, 0, alpha / 8)
        ctx.fill()


def glow(ctx, cx, cy, radius, color, alpha):
    g = cairo.RadialGradient(cx, cy, 0, cx, cy, radius)
    g.add_color_stop_rgba(0, *color, alpha)
    g.add_color_stop_rgba(1, *color, 0)
    ctx.set_source(g)
    ctx.arc(cx, cy, radius, 0, 2 * math.pi)
    ctx.fill()


# ------------------------------------------------------------------ backgrounds
def background(ctx, palette="dusk", seed=0, horizon=0.64):
    top, mid, bot = PALETTES.get(palette, PALETTES["dusk"])
    ctx.set_source(vgrad(0, H, [(0, top), (0.55, mid), (1, bot)]))
    ctx.paint()
    glow(ctx, W * 0.5, H * horizon, W * 0.95, (1.0, 0.78, 0.5), 0.45)
    rnd = random.Random(seed)
    for _ in range(140):  # dust / stars
        x, y = rnd.random() * W, rnd.random() * H * 0.7
        ctx.arc(x, y, rnd.random() * 2.6 + 0.6, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 0.95, 0.85, rnd.random() * 0.35 + 0.05)
        ctx.fill()


def halftone(ctx, alpha=0.06, step=18):
    ctx.set_source_rgba(1, 1, 1, alpha)
    for j, y in enumerate(range(0, H, step)):
        off = (step / 2) if j % 2 else 0
        r = 1.2 + 2.2 * (y / H)
        for x in range(0, W, step):
            ctx.arc(x + off, y, r, 0, 2 * math.pi)
            ctx.new_sub_path()
    ctx.fill()


# ------------------------------------------------------------------ phone parts
def signal_battery(ctx, x, y, w, ink=LCD_INK, s=1.0):
    for i in range(5):
        hh = (8 + i * 7) * s
        ctx.rectangle(x + i * 11 * s, y + 42 * s - hh, 7 * s, hh)
    ctx.rectangle(x + w - 26 * s, y, 18 * s, 42 * s)
    ctx.rectangle(x + w - 22 * s, y - 6 * s, 10 * s, 6 * s)
    ctx.set_source_rgb(*ink)
    ctx.fill()


def lcd_panel(ctx, x, y, w, h, r=24, grid=True):
    rrect(ctx, x, y, w, h, r)
    ctx.set_source(vgrad(y, y + h, [(0, shade(LCD, 1.08)), (1, shade(LCD, 0.86))]))
    ctx.fill()
    if grid:
        ctx.set_source_rgba(*LCD_INK, 0.05)
        ctx.set_line_width(1)
        for gx in np.arange(x, x + w, 9):
            ctx.move_to(gx, y)
            ctx.line_to(gx, y + h)
        for gy in np.arange(y, y + h, 9):
            ctx.move_to(x, gy)
            ctx.line_to(x + w, gy)
        ctx.stroke()
    # inner shadow
    rrect(ctx, x, y, w, h, r)
    ctx.set_source_rgba(0, 0, 0, 0.18)
    ctx.set_line_width(10)
    ctx.stroke()


def pixel_handset(ctx, x, y, cell, ink=LCD_INK):
    """Classic receiver icon (vector, drawn chunky to match the LCD)."""
    cx, cy, r = x + 4 * cell, y + 3.2 * cell, 3.4 * cell
    ctx.save()
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(cell * 1.5)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.arc(cx, cy + r * 0.9, r, math.radians(205), math.radians(335))
    ctx.stroke()
    for a in (205, 335):
        px, py = cx + r * math.cos(math.radians(a)), cy + r * 0.9 + r * math.sin(math.radians(a))
        rrect(ctx, px - cell * 1.3, py - cell * 0.2, cell * 2.6, cell * 1.6, cell * 0.6)
        ctx.fill()
    ctx.restore()


def keypad_phone(ctx, params, seed=0):
    body = hex_rgb(params.get("body", "#2f4f7f"))
    s = 1.0
    bw, bh = 540 * s, 1180 * s
    ctx.save()
    ctx.translate(W / 2, H * 0.555)
    ctx.scale(0.82, 0.82)
    ctx.rotate(math.radians(params.get("tilt", -7)))
    x0, y0 = -bw / 2, -bh / 2
    if params.get("torch"):
        ctx.save()
        ctx.move_to(-18, y0 + 6)
        ctx.line_to(-260, y0 - 700)
        ctx.line_to(260, y0 - 700)
        ctx.line_to(18, y0 + 6)
        ctx.close_path()
        g = cairo.LinearGradient(0, y0, 0, y0 - 700)
        g.add_color_stop_rgba(0, 1, 0.98, 0.85, 0.55)
        g.add_color_stop_rgba(1, 1, 0.98, 0.85, 0)
        ctx.set_source(g)
        ctx.fill()
        ctx.restore()
    soft_shadow(ctx, x0, y0, bw, bh, 140, spread=70, alpha=0.5)
    rrect(ctx, x0, y0, bw, bh, 150)
    ctx.set_source(vgrad(y0, y0 + bh, [(0, shade(body, 1.35)), (0.5, body), (1, shade(body, 0.6))]))
    ctx.fill()
    rrect(ctx, x0 + 6, y0 + 6, bw - 12, bh - 12, 144)
    ctx.set_source_rgba(1, 1, 1, 0.18)
    ctx.set_line_width(5)
    ctx.stroke()
    # face plate
    rrect(ctx, x0 + 40, y0 + 70, bw - 80, 600, 90)
    ctx.set_source(vgrad(y0, y0 + 670, [(0, (0.92, 0.92, 0.95)), (1, (0.70, 0.72, 0.78))]))
    ctx.fill()
    rrect(ctx, -60, y0 + 100, 120, 16, 8)  # earpiece
    ctx.set_source_rgb(0.25, 0.25, 0.3)
    ctx.fill()
    # screen
    rrect(ctx, x0 + 80, y0 + 150, bw - 160, 330, 30)
    ctx.set_source_rgb(0.12, 0.13, 0.16)
    ctx.fill()
    lcd_panel(ctx, x0 + 100, y0 + 170, bw - 200, 290, 18)
    signal_battery(ctx, x0 + 120, y0 + 190, bw - 240, s=0.9)
    text(ctx, params.get("screen", "MENU"), 0, y0 + 345, 78, FONT_LCD, color=LCD_INK)
    text(ctx, "Menu", 0, y0 + 425, 34, FONT_LCD, color=LCD_INK)
    # navi key
    rrect(ctx, -150, y0 + 520, 300, 100, 50)
    ctx.set_source(vgrad(y0 + 520, y0 + 620, [(0, (0.35, 0.37, 0.44)), (1, (0.16, 0.17, 0.21))]))
    ctx.fill()
    # keypad
    labels = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"]
    kw, kh, gap = 128, 84, 22
    kx0, ky0 = -(3 * kw + 2 * gap) / 2, y0 + 720
    for i, lab in enumerate(labels):
        r, c = divmod(i, 3)
        x, y = kx0 + c * (kw + gap), ky0 + r * (kh + gap)
        rrect(ctx, x, y, kw, kh, 38)
        ctx.set_source(vgrad(y, y + kh, [(0, (0.97, 0.97, 0.98)), (1, (0.74, 0.76, 0.82))]))
        ctx.fill()
        text(ctx, lab, x + kw / 2, y + kh / 2, 44, FONT_SANS, color=(0.18, 0.2, 0.26))
    ctx.restore()


def lcd_closeup(ctx, title, sub="", left="", right="", icon=True):
    x, y, w, h = 150, 830, W - 300, 740
    soft_shadow(ctx, x - 40, y - 40, w + 80, h + 80, 90, spread=90, alpha=0.55)
    rrect(ctx, x - 40, y - 40, w + 80, h + 80, 90)
    ctx.set_source(vgrad(y, y + h, [(0, (0.22, 0.24, 0.30)), (1, (0.08, 0.09, 0.12))]))
    ctx.fill()
    lcd_panel(ctx, x, y, w, h, 40)
    signal_battery(ctx, x + 40, y + 40, w - 80, s=1.3)
    cy = y + h * 0.46
    if icon:
        pixel_handset(ctx, W / 2 - 4 * 30, cy - 170, 30)
    text(ctx, title, W / 2, cy + (60 if icon else 0), 100 if len(title) < 12 else 80, FONT_LCD, color=LCD_INK)
    if sub:
        text(ctx, sub, W / 2, cy + 170, 66, FONT_LCD, color=LCD_INK)
    if left:
        text(ctx, left, x + 60, y + h - 70, 56, FONT_LCD, color=LCD_INK, align="left")
    if right:
        text(ctx, right, x + w - 60, y + h - 70, 56, FONT_LCD, color=LCD_INK, align="right")


def phone_screen(ctx, params, seed=0):
    lcd_closeup(ctx, params.get("screen", "INCOMING CALL"), params.get("sub", ""), params.get("left", "Answer"),
                params.get("right", "Reject"))


def missed_call(ctx, params, seed=0):
    lcd_closeup(ctx, params.get("screen", "1 missed call"), params.get("sub", ""), "Show", "Exit")


def snake_game(ctx, params, seed=0):
    x, y, w, h = 150, 800, W - 300, 820
    soft_shadow(ctx, x - 40, y - 40, w + 80, h + 80, 90, spread=90, alpha=0.55)
    rrect(ctx, x - 40, y - 40, w + 80, h + 80, 90)
    ctx.set_source(vgrad(y, y + h, [(0, (0.22, 0.24, 0.30)), (1, (0.08, 0.09, 0.12))]))
    ctx.fill()
    lcd_panel(ctx, x, y, w, h, 40, grid=False)
    text(ctx, params.get("score", "0127"), x + 70, y + 80, 64, FONT_LCD, color=LCD_INK, align="left")
    bx, by, bw, bh = x + 50, y + 140, w - 100, h - 190
    ctx.rectangle(bx, by, bw, bh)
    ctx.set_source_rgb(*LCD_INK)
    ctx.set_line_width(8)
    ctx.stroke()
    cell = 42
    cols, rows = int(bw // cell), int(bh // cell)
    path = []
    c, r = 3, rows - 4
    moves = [(1, 0)] * 6 + [(0, -1)] * 5 + [(1, 0)] * 5 + [(0, 1)] * 3 + [(1, 0)] * 5 + [(0, -1)] * 7 + [(-1, 0)] * 2
    for dc, dr in moves:
        path.append((c, r))
        c, r = c + dc, r + dr
    head = (c, r)
    ox, oy = bx + (bw - cols * cell) / 2, by + (bh - rows * cell) / 2
    for (pc, pr) in path:
        ctx.rectangle(ox + pc * cell + 3, oy + pr * cell + 3, cell - 6, cell - 6)
    ctx.rectangle(ox + head[0] * cell + 1, oy + head[1] * cell + 1, cell - 2, cell - 2)
    ctx.set_source_rgb(*LCD_INK)
    ctx.fill()
    ctx.rectangle(ox + head[0] * cell + cell * 0.55, oy + head[1] * cell + cell * 0.2, 8, 8)
    ctx.set_source_rgb(*LCD)
    ctx.fill()
    fx, fy = ox + (head[0] + 4) * cell + cell / 2, oy + (head[1] + 1) * cell + cell / 2
    ctx.move_to(fx, fy - 16)
    ctx.line_to(fx + 16, fy)
    ctx.line_to(fx, fy + 16)
    ctx.line_to(fx - 16, fy)
    ctx.close_path()
    ctx.set_source_rgb(*LCD_INK)
    ctx.fill()


def big_number(ctx, params, seed=0):
    a, b = params.get("from", "166M"), params.get("to", "894M")
    base = 1700
    heights = [120, 170, 240, 340, 460, 600]
    bw, gap = 130, 40
    x0 = (W - (6 * bw + 5 * gap)) / 2
    for i, hh in enumerate(heights):
        x = x0 + i * (bw + gap)
        rrect(ctx, x, base - hh, bw, hh, 22)
        ctx.set_source(vgrad(base - hh, base, [(0, (1.0, 0.82, 0.40)), (1, (0.95, 0.42, 0.30))]))
        ctx.fill()
    ctx.set_source_rgba(1, 1, 1, 0.5)
    ctx.set_line_width(6)
    ctx.move_to(x0 - 30, base + 4)
    ctx.line_to(W - x0 + 30, base + 4)
    ctx.stroke()
    text(ctx, a, x0 + bw / 2, base - heights[0] - 70, 74, FONT_DISPLAY)
    text(ctx, b, x0 + 5 * (bw + gap) + bw / 2, base - heights[-1] - 90, 120, FONT_DISPLAY, color=(1, 0.93, 0.7))
    text(ctx, params.get("y0", "2006"), x0 + bw / 2, base + 70, 52, FONT_SANS, color=(1, 1, 1), alpha=0.85)
    text(ctx, params.get("y1", "2011"), x0 + 5 * (bw + gap) + bw / 2, base + 70, 52, FONT_SANS, color=(1, 1, 1), alpha=0.85)


def crt_monitor(ctx, params, seed=0):
    cx, top = W / 2, 760
    mw, mh = 920, 780
    x, y = cx - mw / 2, top
    soft_shadow(ctx, x, y, mw, mh + 300, 60, spread=80, alpha=0.5)
    rrect(ctx, cx - 120, y + mh - 10, 240, 120, 20)  # neck
    ctx.set_source_rgb(0.72, 0.69, 0.60)
    ctx.fill()
    rrect(ctx, cx - 300, y + mh + 90, 600, 60, 26)  # foot
    ctx.set_source_rgb(0.80, 0.77, 0.68)
    ctx.fill()
    rrect(ctx, x, y, mw, mh, 60)
    ctx.set_source(vgrad(y, y + mh, [(0, (0.93, 0.90, 0.82)), (1, (0.74, 0.71, 0.62))]))
    ctx.fill()
    sx, sy, sw, sh = x + 80, y + 70, mw - 160, mh - 210
    rrect(ctx, sx - 16, sy - 16, sw + 32, sh + 32, 40)
    ctx.set_source_rgb(0.20, 0.20, 0.22)
    ctx.fill()
    rrect(ctx, sx, sy, sw, sh, 30)
    ctx.save()
    ctx.clip()
    if params.get("game"):
        ctx.set_source(vgrad(sy, sy + sh, [(0, (0.10, 0.05, 0.25)), (0.5, (0.85, 0.30, 0.45)), (0.52, (0.08, 0.06, 0.12)), (1, (0.12, 0.10, 0.18))]))
        ctx.paint()
        hy = sy + sh * 0.51
        glow(ctx, cx, hy, 260, (1.0, 0.75, 0.35), 0.9)
        ctx.set_source_rgba(1, 0.85, 0.5, 0.9)
        ctx.set_line_width(6)
        for k in (-1, 1):
            ctx.move_to(cx + k * 30, hy)
            ctx.line_to(cx + k * sw * 0.55, sy + sh)
        ctx.stroke()
        for i in range(6):
            t = (i + 1) / 7
            yy = hy + (sy + sh - hy) * t * t
            ctx.rectangle(cx - 6 - 10 * t, yy, 12 + 20 * t, 12 + 40 * t)
        ctx.fill()
        rrect(ctx, cx - 130, sy + sh - 170, 260, 110, 30)  # generic car
        ctx.set_source_rgb(0.95, 0.25, 0.30)
        ctx.fill()
        rrect(ctx, cx - 90, sy + sh - 220, 180, 70, 24)
        ctx.set_source_rgb(0.85, 0.20, 0.26)
        ctx.fill()
        for k in (-1, 1):
            ctx.rectangle(cx + k * 95 - 18, sy + sh - 150, 36, 22)
        ctx.set_source_rgb(1, 0.9, 0.6)
        ctx.fill()
    else:
        ctx.set_source(vgrad(sy, sy + sh, [(0, (0.16, 0.36, 0.70)), (1, (0.08, 0.20, 0.45))]))
        ctx.paint()
        ctx.rectangle(sx, sy, sw, 70)
        ctx.set_source_rgb(0.05, 0.12, 0.35)
        ctx.fill()
        text(ctx, params.get("window", "WINDOW"), sx + 30, sy + 36, 40, FONT_SANS, align="left")
        rnd = random.Random(seed)
        for i in range(int(params.get("lines", 4))):
            ly = sy + 110 + i * 130
            ctx.arc(sx + 70, ly + 40, 36, 0, 2 * math.pi)
            ctx.set_source_rgb(*[rnd.uniform(0.5, 1) for _ in range(3)])
            ctx.fill()
            rrect(ctx, sx + 130, ly + 6, sw - 180, 70, 16)
            ctx.set_source_rgba(1, 1, 1, 0.85)
            ctx.fill()
            for k in range(2):
                ctx.rectangle(sx + 155, ly + 24 + k * 22, (sw - 260) * rnd.uniform(0.4, 0.95), 10)
            ctx.set_source_rgba(0.2, 0.3, 0.5, 0.6)
            ctx.fill()
    for yy in np.arange(sy, sy + sh, 6):  # scanlines
        ctx.rectangle(sx, yy, sw, 2)
    ctx.set_source_rgba(0, 0, 0, 0.12)
    ctx.fill()
    ctx.restore()
    ctx.arc(x + mw - 110, y + mh - 70, 16, 0, 2 * math.pi)
    ctx.set_source_rgb(0.3, 0.85, 0.4)
    ctx.fill()
    ky = y + mh + 200
    rrect(ctx, cx - 520, ky, 1040, 170, 26)
    ctx.set_source(vgrad(ky, ky + 170, [(0, (0.90, 0.87, 0.79)), (1, (0.70, 0.67, 0.58))]))
    ctx.fill()
    for r in range(3):
        for c in range(16):
            rrect(ctx, cx - 490 + c * 61, ky + 20 + r * 48, 52, 38, 8)
    ctx.set_source_rgb(0.97, 0.95, 0.90)
    ctx.fill()


def tv_set(ctx, params, seed=0):
    cx, cy = W / 2, H * 0.56
    tw, th = 980, 800
    x, y = cx - tw / 2, cy - th / 2
    ctx.set_source_rgb(0.15, 0.12, 0.10)
    ctx.set_line_width(10)
    for k in (-1, 1):
        ctx.move_to(cx, y)
        ctx.line_to(cx + k * 300, y - 380)
    ctx.stroke()
    for k in (-1, 1):
        ctx.arc(cx + k * 300, y - 380, 18, 0, 2 * math.pi)
        ctx.fill()
    soft_shadow(ctx, x, y, tw, th, 70, spread=90, alpha=0.55)
    rrect(ctx, x, y, tw, th, 70)
    ctx.set_source(vgrad(y, y + th, [(0, (0.55, 0.33, 0.18)), (1, (0.30, 0.17, 0.08))]))
    ctx.fill()
    for i in range(14):  # wood grain
        ctx.move_to(x + 20, y + 40 + i * 58)
        ctx.curve_to(x + tw * 0.3, y + 30 + i * 58, x + tw * 0.6, y + 60 + i * 58, x + tw - 20, y + 44 + i * 58)
    ctx.set_source_rgba(0, 0, 0, 0.12)
    ctx.set_line_width(4)
    ctx.stroke()
    sx, sy, sw, sh = x + 70, y + 70, tw - 330, th - 140
    rrect(ctx, sx - 14, sy - 14, sw + 28, sh + 28, 70)
    ctx.set_source_rgb(0.08, 0.08, 0.09)
    ctx.fill()
    rrect(ctx, sx, sy, sw, sh, 60)
    ctx.save()
    ctx.clip()
    if params.get("screen") == "bars":
        cols = [(0.9, 0.9, 0.9), (0.9, 0.9, 0.1), (0.1, 0.85, 0.9), (0.1, 0.8, 0.1), (0.85, 0.1, 0.8), (0.85, 0.1, 0.1), (0.1, 0.1, 0.85)]
        bw = sw / len(cols)
        for i, c in enumerate(cols):
            ctx.rectangle(sx + i * bw, sy, bw + 1, sh * 0.72)
            ctx.set_source_rgb(*c)
            ctx.fill()
        ctx.rectangle(sx, sy + sh * 0.72, sw, sh * 0.28)
        ctx.set_source_rgb(0.08, 0.08, 0.12)
        ctx.fill()
    else:
        ctx.set_source(vgrad(sy, sy + sh, [(0, (0.35, 0.60, 0.85)), (1, (0.10, 0.22, 0.45))]))
        ctx.paint()
        glow(ctx, sx + sw / 2, sy + sh / 2, sw * 0.6, (0.9, 0.95, 1.0), 0.6)
    rnd = random.Random(seed)
    for _ in range(900):  # static
        ctx.rectangle(sx + rnd.random() * sw, sy + rnd.random() * sh, 4, 3)
    ctx.set_source_rgba(1, 1, 1, 0.10)
    ctx.fill()
    for yy in np.arange(sy, sy + sh, 7):
        ctx.rectangle(sx, yy, sw, 2)
    ctx.set_source_rgba(0, 0, 0, 0.14)
    ctx.fill()
    g = cairo.RadialGradient(sx + sw / 2, sy + sh / 2, sw * 0.2, sx + sw / 2, sy + sh / 2, sw * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.6)
    ctx.set_source(g)
    ctx.paint()
    ctx.restore()
    px = x + tw - 220
    for i in range(2):
        ctx.arc(px + 80, y + 170 + i * 170, 54, 0, 2 * math.pi)
        ctx.set_source(vgrad(y, y + 400, [(0, (0.85, 0.80, 0.70)), (1, (0.45, 0.40, 0.35))]))
        ctx.fill()
    for i in range(7):
        rrect(ctx, px + 20, y + 470 + i * 38, 120, 14, 7)
    ctx.set_source_rgba(0, 0, 0, 0.45)
    ctx.fill()
    for k in (0.15, 0.85):
        ctx.rectangle(x + tw * k - 20, y + th, 40, 70)
    ctx.set_source_rgb(0.2, 0.12, 0.06)
    ctx.fill()


def smartphone(ctx, params, seed=0):
    pw, ph = 600, 1200
    ctx.save()
    ctx.translate(W / 2, H * 0.565)
    ctx.scale(0.84, 0.84)
    ctx.rotate(math.radians(params.get("tilt", 6)))
    x, y = -pw / 2, -ph / 2
    soft_shadow(ctx, x, y, pw, ph, 90, spread=90, alpha=0.55)
    rrect(ctx, x, y, pw, ph, 90)
    ctx.set_source_rgb(0.06, 0.06, 0.08)
    ctx.fill()
    sx, sy, sw, sh = x + 26, y + 26, pw - 52, ph - 52
    rrect(ctx, sx, sy, sw, sh, 68)
    ctx.set_source(vgrad(sy, sy + sh, [(0, (0.15, 0.25, 0.55)), (1, (0.55, 0.25, 0.45))]))
    ctx.fill()
    rnd = random.Random(seed)
    for r in range(5):
        for c in range(4):
            ix, iy = sx + 40 + c * 128, sy + 160 + r * 150
            rrect(ctx, ix, iy, 96, 96, 26)
            h = rnd.random()
            ctx.set_source_rgb(0.5 + 0.5 * math.sin(h * 6.28), 0.5 + 0.5 * math.sin(h * 6.28 + 2), 0.5 + 0.5 * math.sin(h * 6.28 + 4))
            ctx.fill()
    rrect(ctx, sx + 40, sy + sh - 150, sw - 80, 110, 40)
    ctx.set_source_rgba(1, 1, 1, 0.25)
    ctx.fill()
    label = params.get("label", "")
    if label:
        ctx.arc(0, 40, 170, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 0.85, 0.35, 0.95)
        ctx.fill()
        text(ctx, label, 0, 40, 150, FONT_DISPLAY, color=(0.12, 0.08, 0.15))
    ctx.move_to(x + 30, y + 60)
    ctx.line_to(x + pw * 0.75, y + 60)
    ctx.line_to(x + 30, y + ph * 0.55)
    ctx.close_path()
    ctx.set_source_rgba(1, 1, 1, 0.07)
    ctx.fill()
    ctx.restore()


def sea_link(ctx, params, seed=0):
    hy = H * 0.60
    ctx.rectangle(0, hy, W, H - hy)
    ctx.set_source(vgrad(hy, H, [(0, (0.95, 0.55, 0.35)), (0.3, (0.30, 0.20, 0.35)), (1, (0.05, 0.06, 0.15))]))
    ctx.fill()
    rnd = random.Random(seed)
    for i in range(70):
        yy = hy + 20 + i * 12
        ww = rnd.uniform(40, 260)
        ctx.rectangle(W / 2 - ww / 2 + rnd.uniform(-200, 200), yy, ww, 3)
    ctx.set_source_rgba(1, 0.8, 0.5, 0.25)
    ctx.fill()
    for i in range(60):  # skyline lights
        ctx.rectangle(rnd.uniform(0, W), hy - rnd.uniform(4, 60), 4, 4)
    ctx.set_source_rgba(1, 0.85, 0.6, 0.6)
    ctx.fill()
    deck = hy - 120
    ctx.set_source_rgb(0.07, 0.06, 0.12)
    ctx.move_to(-20, deck + 30)
    ctx.curve_to(W * 0.3, deck - 10, W * 0.7, deck - 10, W + 20, deck + 30)
    ctx.line_to(W + 20, deck + 60)
    ctx.curve_to(W * 0.7, deck + 20, W * 0.3, deck + 20, -20, deck + 60)
    ctx.close_path()
    ctx.fill()
    for tx, th in ((W * 0.34, 820), (W * 0.78, 560)):
        top = deck - th
        ctx.move_to(tx - 70, deck + 40)
        ctx.line_to(tx - 8, top)
        ctx.line_to(tx + 8, top)
        ctx.line_to(tx + 70, deck + 40)
        ctx.line_to(tx + 40, deck + 40)
        ctx.line_to(tx, top + 140)
        ctx.line_to(tx - 40, deck + 40)
        ctx.close_path()
        ctx.fill()
        ctx.set_line_width(3)
        for k in range(1, 12):
            for sgn in (-1, 1):
                ctx.move_to(tx, top + 40 + k * 8)
                ctx.line_to(tx + sgn * k * th * 0.055, deck + 8)
        ctx.stroke()
    for i in range(30):
        ctx.arc(i * W / 29, deck + 10 - 22 * math.sin(math.pi * i / 29), 5, 0, 2 * math.pi)
        ctx.new_sub_path()
    ctx.set_source_rgba(1, 0.85, 0.5, 0.95)
    ctx.fill()


def local_train(ctx, params, seed=0):
    metro = params.get("variant") == "metro"
    ty, th = H * 0.40, 760
    ctx.set_source_rgba(0.1, 0.1, 0.12, 0.85)
    ctx.set_line_width(4)
    for k in range(3):
        ctx.move_to(0, ty - 220 + k * 30)
        ctx.line_to(W, ty - 200 + k * 30)
    ctx.stroke()
    ctx.rectangle(0, ty + th - 10, W, H - ty - th + 10)  # platform
    ctx.set_source(vgrad(ty + th, H, [(0, (0.35, 0.32, 0.30)), (1, (0.12, 0.11, 0.12))]))
    ctx.fill()
    ctx.rectangle(0, ty + th + 40, W, 26)
    ctx.set_source_rgb(0.95, 0.80, 0.25)
    ctx.fill()
    body = (0.80, 0.82, 0.86) if metro else (0.90, 0.86, 0.76)
    band = (0.10, 0.35, 0.75) if metro else (0.55, 0.12, 0.16)
    rrect(ctx, -60, ty, W + 120, th, 50)
    ctx.set_source(vgrad(ty, ty + th, [(0, shade(body, 1.08)), (1, shade(body, 0.78))]))
    ctx.fill()
    ctx.rectangle(-60, ty + th * 0.62, W + 120, 70)
    ctx.set_source_rgb(*band)
    ctx.fill()
    ctx.rectangle(-60, ty + 40, W + 120, 26)
    ctx.fill()
    rnd = random.Random(seed)
    doors = [W * 0.08, W * 0.62]
    for dx in doors:
        rrect(ctx, dx, ty + 110, 230, th - 120, 20)
        ctx.set_source_rgb(0.08, 0.07, 0.09)
        ctx.fill()
        glow(ctx, dx + 115, ty + 260, 160, (1, 0.85, 0.55), 0.35)
        for p in range(2):  # passenger silhouettes
            px = dx + 60 + p * 100
            ctx.arc(px, ty + 260 + rnd.uniform(-20, 20), 32, 0, 2 * math.pi)
            ctx.set_source_rgb(0.03, 0.03, 0.04)
            ctx.fill()
            rrect(ctx, px - 46, ty + 300, 92, 300, 40)
            ctx.fill()
    for wx in (W * 0.30, W * 0.42, W * 0.84):
        rrect(ctx, wx, ty + 130, 120, 210, 26)
        ctx.set_source_rgb(0.12, 0.12, 0.16)
        ctx.fill()
        for b in range(5):
            ctx.rectangle(wx + 8 + b * 22, ty + 130, 6, 210)
        ctx.set_source_rgba(0.6, 0.6, 0.6, 0.6)
        ctx.fill()
    ctx.set_source_rgba(1, 1, 1, 0.22)
    for i in range(14):  # speed lines
        yy = rnd.uniform(ty, ty + th)
        ctx.rectangle(rnd.uniform(-200, W), yy, rnd.uniform(120, 420), 4)
    ctx.fill()


def sea_promenade(ctx, params, seed=0):
    hy = H * 0.56
    ctx.rectangle(0, hy, W, H - hy)
    ctx.set_source(vgrad(hy, H, [(0, (0.95, 0.62, 0.40)), (0.35, (0.35, 0.25, 0.40)), (1, (0.06, 0.06, 0.14))]))
    ctx.fill()
    for i in range(40):  # a sweeping necklace of street lights
        t = i / 39
        x = -40 + t * (W + 80)
        y = hy - 30 - 260 * t + 140 * t * t
        ctx.arc(x, y, 5 + 5 * (1 - t), 0, 2 * math.pi)
        ctx.new_sub_path()
    ctx.set_source_rgba(1, 0.86, 0.55, 0.95)
    ctx.fill()
    wall = H * 0.74
    ctx.rectangle(0, wall, W, H - wall)
    ctx.set_source_rgb(0.05, 0.04, 0.07)
    ctx.fill()
    for i, px in enumerate((W * 0.28, W * 0.50, W * 0.72)):  # three friends on the sea wall, seen from behind
        lift = (i % 2) * 26
        ctx.save()
        ctx.translate(px, wall)
        ctx.rotate(math.radians((-6, 3, 8)[i]))
        top = -290 - lift
        ctx.move_to(-190, 40)
        ctx.line_to(-180, top + 120)
        ctx.curve_to(-176, top + 30, -130, top, -60, top)
        ctx.line_to(60, top)
        ctx.curve_to(130, top, 176, top + 30, 180, top + 120)
        ctx.line_to(190, 40)
        ctx.close_path()
        ctx.fill()
        ctx.rectangle(-36, top - 50, 72, 70)  # neck
        ctx.fill()
        ctx.save()
        ctx.translate(0, top - 120)
        ctx.scale(0.86, 1.0)
        ctx.arc(0, 0, 82, 0, 2 * math.pi)  # head
        ctx.restore()
        ctx.fill()
        ctx.restore()


def comment_bubble(ctx, params, seed=0):
    bx, by, bw, bh = 190, 860, W - 380, 560
    soft_shadow(ctx, bx, by, bw, bh, 120, spread=80, alpha=0.45)
    rrect(ctx, bx, by, bw, bh, 120)
    ctx.move_to(bx + 220, by + bh - 4)
    ctx.line_to(bx + 160, by + bh + 160)
    ctx.line_to(bx + 380, by + bh - 4)
    ctx.close_path()
    ctx.set_source_rgb(0.99, 0.97, 0.93)
    ctx.fill()
    for i in range(3):
        ctx.arc(W / 2 + (i - 1) * 170, by + bh / 2, 46, 0, 2 * math.pi)
        ctx.set_source_rgb(0.95, 0.45, 0.35)
        ctx.fill()


def portal(ctx, params, seed=0):
    cx, cy = W / 2, H * 0.47
    for i in range(18, 0, -1):
        r = i * 62
        ctx.arc(cx, cy, r, 0, 2 * math.pi)
        k = i / 18
        ctx.set_source_rgba(0.5 + 0.5 * k, 0.35 + 0.3 * (1 - k), 0.75 - 0.4 * k, 0.10 + 0.04 * (i % 2))
        ctx.fill()
    ctx.set_line_width(6)
    for i in range(60):
        a = i / 60 * 2 * math.pi
        r0, r1 = 470, 470 + (40 if i % 5 == 0 else 18)
        ctx.move_to(cx + r0 * math.cos(a), cy + r0 * math.sin(a))
        ctx.line_to(cx + r1 * math.cos(a), cy + r1 * math.sin(a))
    ctx.set_source_rgba(1, 0.9, 0.7, 0.8)
    ctx.stroke()
    glow(ctx, cx, cy, 420, (1, 0.9, 0.75), 0.9)


def end_card(ctx, params, seed=0):
    cx, cy = W / 2, H * 0.255
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(0.78, 0.78)
    ctx.translate(-cx, -cy)
    ctx.arc(cx, cy, 250, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 0.85, 0.5, 0.12)
    ctx.fill()
    ctx.arc(cx, cy, 250, 0, 2 * math.pi)
    ctx.set_line_width(14)
    ctx.set_source_rgb(1, 0.85, 0.5)
    ctx.stroke()
    for i in range(12):
        a = i / 12 * 2 * math.pi
        ctx.move_to(cx + 200 * math.cos(a), cy + 200 * math.sin(a))
        ctx.line_to(cx + 230 * math.cos(a), cy + 230 * math.sin(a))
    ctx.set_line_width(10)
    ctx.stroke()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_width(18)
    ctx.move_to(cx, cy)
    ctx.line_to(cx, cy - 150)
    ctx.move_to(cx, cy)
    ctx.line_to(cx - 110, cy + 60)
    ctx.stroke()
    ctx.arc_negative(cx, cy, 330, -0.6, -2.4)  # rewind arrow
    ctx.set_line_width(12)
    ctx.stroke()
    ctx.restore()


def memory_card(ctx, params, seed=0):
    ctx.save()
    ctx.translate(W / 2, H * 0.56)
    ctx.scale(0.82, 0.82)
    ctx.rotate(math.radians(-5))
    pw, ph = 900, 1050
    soft_shadow(ctx, -pw / 2, -ph / 2, pw, ph, 20, spread=80, alpha=0.5)
    ctx.rectangle(-pw / 2, -ph / 2, pw, ph)
    ctx.set_source_rgb(0.98, 0.96, 0.92)
    ctx.fill()
    ctx.rectangle(-pw / 2 + 50, -ph / 2 + 50, pw - 100, ph - 270)
    ctx.set_source(vgrad(-ph / 2, ph / 2 - 220, [(0, (0.25, 0.20, 0.45)), (1, (0.98, 0.62, 0.38))]))
    ctx.fill()
    glow(ctx, 0, 0, 300, (1, 0.85, 0.6), 0.8)
    t = params.get("label", "")
    if t:
        text(ctx, t, 0, ph / 2 - 110, 64, FONT_SANS, color=(0.2, 0.18, 0.22))
    ctx.restore()


MOTIFS = {
    "keypad_phone": keypad_phone, "phone_screen": phone_screen, "missed_call": missed_call,
    "snake_game": snake_game, "big_number": big_number, "crt_monitor": crt_monitor, "tv_set": tv_set,
    "smartphone": smartphone, "sea_link": sea_link, "local_train": local_train, "sea_promenade": sea_promenade,
    "comment_bubble": comment_bubble, "portal": portal, "end_card": end_card, "memory_card": memory_card,
}


def render_scene(motif: str, params: dict | None = None, palette: str = "dusk", seed: int = 0) -> np.ndarray:
    """Return an HxWx3 uint8 BGR image."""
    params = params or {}
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    background(ctx, palette, seed)
    MOTIFS.get(motif, memory_card)(ctx, params, seed)
    halftone(ctx, 0.045)
    surf.flush()
    buf = np.ndarray((H, W, 4), np.uint8, buffer=surf.get_data()).copy()
    img = buf[:, :, :3]  # cairo RGB24 is BGRx in memory on little-endian -> already BGR
    rng = np.random.default_rng(seed)
    grain = rng.integers(0, 10, size=(H // 2, W // 2, 1), dtype=np.uint8)
    grain = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)
    return np.ascontiguousarray(np.clip(img.astype(np.int16) + grain - 5, 0, 255).astype(np.uint8))
