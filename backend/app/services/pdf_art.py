"""PDF uchun milliy bezaklar — fpdf2 vektor yo'llari bilan chiziladi.

Chizmalar ilovadagi original SVG naqshlardan olingan (app/src/components/patterns.tsx, logo.tsx, seedling.tsx):
girih yulduzi, atlas/ikat to'lqini, islimiy novda, Novda bargi logotipi, o'suvchi nihol. Hech biri internetdan
ko'chirilmagan. Yangi chizmalar (islimiy hoshiya, Novda AI muhri) shu motivlardan shu yerda yasalgan.

Qoida: bezak faqat hoshiya, burchak va bo'lim ajratgichlarida — matn ustiga tushmaydi.
"""
from __future__ import annotations

import math
import random
import re
from contextlib import nullcontext

from fpdf.drawing import DeviceRGB
from fpdf.enums import PathPaintRule

# ------------------------------------------------------------------ ranglar (ilova: app/src/lib/theme.ts)
IVORY = (251, 248, 241)
WHITE = (255, 255, 255)
TEXT = (31, 42, 60)          # to'q ko'k-kulrang matn
MUTED = (85, 98, 116)
BORDER = (228, 220, 203)
SURFACE_ALT = (243, 238, 226)
LAPIS = (30, 77, 140)
TURQ = (31, 163, 163)        # faqat bezak va yirik elementlar
PRIMARY = (17, 112, 111)     # feruza matni (kontrast AA)
TERRA = (200, 100, 59)
TERRA_TXT = (166, 78, 40)
SAFFRON = (227, 167, 47)
WARN = (138, 95, 0)
LEAF_ON = (43, 127, 74)
LEAF_OFF = (216, 207, 188)
MINT = (230, 244, 243)
# grafik palitrasi (dataviz validator: rang ko'rmaslikda ham ajraladi) — lojuvard, feruza, za'faron
CHART = ((45, 98, 173), (31, 163, 163), (227, 167, 47))


def tint(c: tuple, a: float, bg: tuple = WHITE) -> tuple:
    """c rangni bg bilan aralashtiradi: a=1 — to'liq rang, a=0.1 — juda och."""
    return tuple(round(bg[i] + (c[i] - bg[i]) * a) for i in range(3))


def _rgb(c):
    return DeviceRGB(c[0] / 255, c[1] / 255, c[2] / 255)


# ------------------------------------------------------------------ SVG yo'l (path) o'quvchi va affin o'zgartirish
_TOK = re.compile(r"[MmLlHhVvCcZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def parse(d: str) -> list[tuple]:
    """SVG path matni -> mutlaq buyruqlar: ('M',x,y) ('L',x,y) ('C',x1,y1,x2,y2,x,y) ('Z',)."""
    toks = _TOK.findall(d)
    out: list[tuple] = []
    i, cmd = 0, None
    x = y = sx = sy = 0.0

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                out.append(("Z",))
                x, y = sx, sy
                continue
        rel = cmd.islower()
        c = cmd.upper()
        if c == "M":
            nx, ny = num(), num()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            sx, sy = x, y
            out.append(("M", x, y))
            cmd = "l" if rel else "L"  # M dan keyingi juftliklar — chiziq
        elif c == "L":
            nx, ny = num(), num()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            out.append(("L", x, y))
        elif c == "H":
            v = num()
            x = x + v if rel else v
            out.append(("L", x, y))
        elif c == "V":
            v = num()
            y = y + v if rel else v
            out.append(("L", x, y))
        elif c == "C":
            p = [num() for _ in range(6)]
            if rel:
                p = [p[0] + x, p[1] + y, p[2] + x, p[3] + y, p[4] + x, p[5] + y]
            out.append(("C", *p))
            x, y = p[4], p[5]
        else:  # noqa: PLR5501 — qo'llanmaydigan buyruq: o'tkazib yuboramiz
            i += 1
    return out


IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mat(a=1.0, b=0.0, c=0.0, d=1.0, e=0.0, f=0.0):
    return (a, b, c, d, e, f)


def mul(m1, m2):
    """m1 ∘ m2 (avval m2, keyin m1) — SVG transform="m1 m2" tartibi."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def chain(*ms):
    """chain(A, B, C) = A∘B∘C — SVG'dagi transform="A B C" bilan bir xil."""
    out = IDENT
    for m in ms:
        out = mul(out, m)
    return out


def tr(x, y):
    return (1.0, 0.0, 0.0, 1.0, x, y)


def sc(sx, sy=None):
    return (sx, 0.0, 0.0, sx if sy is None else sy, 0.0, 0.0)


def rot(deg):
    a = math.radians(deg)
    return (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0.0, 0.0)


def ap(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def draw(pdf, d, m=IDENT, fill=None, stroke=None, lw=0.3, fill_op=None, stroke_op=None, dash=None):
    """SVG yo'lini (matn yoki parse() natijasi) m o'zgartirish bilan chizadi. Koordinatalar — mm."""
    cmds = parse(d) if isinstance(d, str) else d
    rule = (PathPaintRule.STROKE_FILL_NONZERO if fill and stroke else
            PathPaintRule.FILL_NONZERO if fill else PathPaintRule.STROKE)
    with pdf.new_path(paint_rule=rule) as p:
        st = p.style
        if fill == "pattern":
            pass  # joriy pdf.use_pattern(...) gradienti bilan bo'yaladi
        elif fill:
            st.fill_color = _rgb(fill)
            if fill_op is not None:
                st.fill_opacity = fill_op
        if stroke:
            st.stroke_color = _rgb(stroke)
            st.stroke_width = lw
            st.stroke_cap_style = "round"
            st.stroke_join_style = "round"
            if stroke_op is not None:
                st.stroke_opacity = stroke_op
            if dash:
                st.stroke_dash_pattern = dash
        for c in cmds:
            if c[0] == "M":
                p.move_to(*ap(m, c[1], c[2]))
            elif c[0] == "L":
                p.line_to(*ap(m, c[1], c[2]))
            elif c[0] == "C":
                p.curve_to(*ap(m, c[1], c[2]), *ap(m, c[3], c[4]), *ap(m, c[5], c[6]))
            else:
                p.close()


def poly(pdf, pts, fill=None, stroke=None, lw=0.3, closed=True, fill_op=None, stroke_op=None, dash=None):
    cmds = [("M", *pts[0])] + [("L", *p) for p in pts[1:]] + ([("Z",)] if closed else [])
    draw(pdf, cmds, fill=fill, stroke=stroke, lw=lw, fill_op=fill_op, stroke_op=stroke_op, dash=dash)


def circle(pdf, cx, cy, r, fill=None, stroke=None, lw=0.3, fill_op=None, stroke_op=None, dash=None):
    k = 0.5523 * r
    cmds = [("M", cx + r, cy), ("C", cx + r, cy + k, cx + k, cy + r, cx, cy + r),
            ("C", cx - k, cy + r, cx - r, cy + k, cx - r, cy), ("C", cx - r, cy - k, cx - k, cy - r, cx, cy - r),
            ("C", cx + k, cy - r, cx + r, cy - k, cx + r, cy), ("Z",)]
    draw(pdf, cmds, fill=fill, stroke=stroke, lw=lw, fill_op=fill_op, stroke_op=stroke_op, dash=dash)


def star_pts(cx, cy, R, r, n=8, rot0=0.0):
    pts = []
    for i in range(n * 2):
        a = rot0 + math.pi * i / n
        rad = R if i % 2 == 0 else r
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    return pts


# ------------------------------------------------------------------ girih (patterns.tsx: GirihBackground)
_T = 72.0
_C = _T / 2


def _girih_cmds():
    cmds = []
    for pts in (star_pts(_C, _C, 20, 11.5, 8, -math.pi / 8), star_pts(_C, _C, 9, 5.2, 8, 0)):
        cmds += [("M", *pts[0])] + [("L", *p) for p in pts[1:]] + [("Z",)]
    for d in (0, 90, 180, 270):
        a1, a2, a3 = math.radians(d - 22.5), math.radians(d + 22.5), math.radians(d)
        cmds += [("M", _C + 20 * math.cos(a1), _C + 20 * math.sin(a1)), ("L", _C + _C * math.cos(a3), _C + _C * math.sin(a3)),
                 ("L", _C + 20 * math.cos(a2), _C + 20 * math.sin(a2))]
    t = _T
    cmds += [("M", 0, 12), ("L", 12, 0), ("M", t - 12, 0), ("L", t, 12), ("M", t, t - 12), ("L", t - 12, t),
             ("M", 12, t), ("L", 0, t - 12)]
    return cmds


GIRIH = _girih_cmds()


def girih_tile(pdf, x, y, size, color, lw=0.25, op=None):
    m = chain(tr(x, y), sc(size / _T))
    draw(pdf, GIRIH, m, stroke=color, lw=lw, stroke_op=op)
    circle(pdf, x + size / 2, y + size / 2, size * 2 / _T, fill=color, fill_op=op)


def girih_field(pdf, x, y, w, h, tile=18.0, color=LAPIS, op_top=0.04, op_bottom=0.08):
    """Juda och girih fon (5-8%): pastga qarab biroz to'qlashadi. Faqat bezak maydonida (matn ustida emas)."""
    rows = int(math.ceil(h / tile)) + 1
    cols = int(math.ceil(w / tile)) + 1
    with pdf.rect_clip(x, y, w, h):
        for r in range(rows):
            op = op_top + (op_bottom - op_top) * (r / max(1, rows - 1))
            for c in range(cols):
                girih_tile(pdf, x + c * tile, y + r * tile, tile, color, lw=tile * 1.2 / _T, op=op)


def girih_star(pdf, cx, cy, R, color, fill=True, lw=0.25, op=None):
    """Bitta sakkiz qirrali girih yulduzi (xotam) — ajratgich va muhr uchun."""
    pts = star_pts(cx, cy, R, R * 0.58, 8, -math.pi / 8)
    if fill:
        poly(pdf, pts, fill=color, fill_op=op)
    else:
        poly(pdf, pts, stroke=color, lw=lw, stroke_op=op)


def divider(pdf, cx, y, w, color=TURQ):
    """Bo'lim ajratgich: ingichka chiziq — girih yulduzi — chiziq."""
    pdf.set_draw_color(*tint(color, 0.55))
    pdf.set_line_width(0.25)
    pdf.line(cx - w / 2, y, cx - 3.2, y)
    pdf.line(cx + 3.2, y, cx + w / 2, y)
    girih_star(pdf, cx, y, 1.9, color, fill=False, lw=0.3)
    circle(pdf, cx, y, 0.45, fill=color)


# ------------------------------------------------------------------ atlas / ikat (patterns.tsx: IkatBorder)
def _ikat_diamond(x, w, h):
    m, yc = x + w / 2, h / 2
    pts = [(x, yc),
           (m - w * 0.28, yc - h * 0.32), (m - w * 0.22, yc - h * 0.18), (m - w * 0.12, yc - h * 0.5),
           (m, yc - h * 0.42), (m + w * 0.12, yc - h * 0.5), (m + w * 0.22, yc - h * 0.18), (m + w * 0.28, yc - h * 0.32),
           (x + w, yc),
           (m + w * 0.28, yc + h * 0.32), (m + w * 0.22, yc + h * 0.18), (m + w * 0.12, yc + h * 0.5),
           (m, yc + h * 0.42), (m - w * 0.12, yc + h * 0.5), (m - w * 0.22, yc + h * 0.18), (m - w * 0.28, yc + h * 0.32)]
    return pts


def ikat_band(pdf, x, y, w, h=1.6, colors=(TURQ, LAPIS), notch=WHITE):
    """Ingichka atlas to'lqini: chetlari "yoyilgan" romblar ketma-ketligi (bo'lim sarlavhasi ostida, sahifa pastida)."""
    dw = h * 3.6
    n = int(math.ceil(w / dw))
    with pdf.rect_clip(x, y, w, h):
        for i in range(n):
            pts = [(px, py + y) for px, py in _ikat_diamond(x + i * dw, dw, h)]
            poly(pdf, pts, fill=colors[i % len(colors)])
            cx = x + i * dw + dw / 2
            pdf.set_draw_color(*notch)
            pdf.set_line_width(h * 0.14)
            pdf.line(cx - dw * 0.055, y + h / 2, cx + dw * 0.055, y + h / 2)


# ------------------------------------------------------------------ islimiy novda
_ISLIMI_STEM = "M3,37 C3,20 12,7 29,4 C36,3 39,8 36,12 C33,16 28,13 30,10"
_ISLIMI_LEAF = "M10,22 C6,16 9,10 15,10 C14,14 16,17 19,18 C15,19 12,21 10,22 Z"
_ISLIMI_LEAF2 = "M20,9 C19,5 22,2 26,3 C24,5 24,7 25,9 C23,9 21,9 20,9 Z"
_ISLIMI_BUD = "M5,31 C1,29 1,25 4,24 C6,26 7,28 5,31 Z"


def islimi_corner(pdf, x, y, size, corner="tl", color=TURQ, bud=TERRA, op=0.55):
    """Kartochka/sahifa burchagidagi kichik islimiy (patterns.tsx: IslimiCorner). x, y — burchak kvadratining chap-yuqorisi."""
    fx = corner in ("tr", "br")
    fy = corner in ("bl", "br")
    m = chain(tr(x, y), sc(size / 40), tr(40 if fx else 0, 40 if fy else 0), sc(-1 if fx else 1, -1 if fy else 1))
    draw(pdf, _ISLIMI_STEM, m, stroke=color, lw=1.6 * size / 40, stroke_op=op)
    draw(pdf, _ISLIMI_LEAF, m, fill=color, fill_op=op)
    draw(pdf, _ISLIMI_LEAF2, m, fill=color, fill_op=op * 0.8)
    draw(pdf, _ISLIMI_BUD, m, fill=bud, fill_op=op * 0.8)


# barg (seedling.tsx): poyadan chiqib, uchi qayrilgan — 26 birlik uzunlikda
_LEAF = "M0,0 C6,-8 18,-10 26,-4 C20,2 10,5 0,0 Z"
_VEIN = "M1,-0.5 C8,-3 15,-4.5 22,-4"
_CURL = "M0,0 C0,-5 4,-7 6,-5 C8,-3 6,0 4,-1"


_SPIRAL = "M0,0 C-2,-5 1,-10 6,-10 C10,-10 11,-6 9,-4 C7,-2 5,-4 6,-6"


def islimi_border(pdf, x, y, w, h=10.0, stem=TURQ, rule=LAPIS, bud=SAFFRON):
    """Muqova tepasidagi ingichka islimiy hoshiya: to'lqinsimon novda, navbatma-navbat barg va jingalak (original chizma).
    Barglar va jingalaklar hoshiya ichida qoladi (kesilmaydi)."""
    mid = y + h / 2
    a = h * 0.17
    period = h * 2.6
    n = int(math.ceil(w / period))
    pdf.set_draw_color(*rule)
    pdf.set_line_width(0.3)
    pdf.line(x, y, x + w, y)
    pdf.line(x, y + h, x + w, y + h)
    pdf.set_line_width(0.12)
    pdf.line(x, y + 0.8, x + w, y + 0.8)
    pdf.line(x, y + h - 0.8, x + w, y + h - 0.8)
    s = h * 0.0135
    with pdf.rect_clip(x, y + 1.0, w, h - 2.0):
        cmds = [("M", x, mid)]
        for i in range(n):
            x0 = x + i * period
            cmds.append(("C", x0 + period * 0.17, mid - a, x0 + period * 0.33, mid - a, x0 + period * 0.5, mid))
            cmds.append(("C", x0 + period * 0.67, mid + a, x0 + period * 0.83, mid + a, x0 + period, mid))
        draw(pdf, cmds, stroke=stem, lw=0.35)
        for i in range(n):
            x0 = x + i * period
            for half, sign in ((0.0, 1), (0.5, -1)):
                # yuqori to'lqinda barg o'ngga-yuqoriga va jingalak; pastki to'lqinda — 180° aylantirilgan aksi
                bx, by = x0 + period * (half + 0.31), mid - sign * a * 0.95
                lm = chain(tr(bx, by), rot(-22 if sign > 0 else 158), sc(s))
                draw(pdf, _LEAF, lm, fill=stem)
                draw(pdf, _VEIN, lm, stroke=WHITE, lw=0.1)
                sx, sy = x0 + period * (half + 0.2), mid - sign * a * 0.92
                draw(pdf, _SPIRAL, chain(tr(sx, sy), rot(0 if sign > 0 else 180), sc(s * 1.45)), stroke=stem, lw=0.28)
            circle(pdf, x0 + period * 0.5, mid, h * 0.05, fill=bud)
            circle(pdf, x0 + period, mid, h * 0.035, fill=rule)


# ------------------------------------------------------------------ Novda logotipi (logo.tsx, 64 birlik)
_LOGO_STEM = "M30 56 C 30 48, 28 44, 24 41 C 20 38, 21 33, 25 33 C 28 33, 28 37, 25.5 37"
_LOGO_LEAF = "M30 46 C 26 34, 30 18, 50 10 C 52 20, 50 28, 44 33 C 47 33, 49 35, 50 37 C 44 42, 36 45, 30 46 Z"
_LOGO_VEIN = "M31 44 C 35 36, 40 27, 47 15"
_LOGO_VEIN2 = "M36 37 C 39 37, 41 35, 40.5 33 M 40 30 C 42.5 30, 44 28.5, 43.5 26.5"
_LOGO_BUDSTEM = "M24 47.5 C 26 48.5, 28 49.5, 29.5 52"


def logo(pdf, x, y, size, mono=None, ring=True):
    """Novda logotipi: islimiy uslubdagi ikki bo'lakli barg, jingalak tomir, za'faron g'uncha."""
    k = size / 64
    m = chain(tr(x, y), sc(k))
    if ring and not mono:
        circle(pdf, x + 32 * k, y + 32 * k, 31 * k, fill=IVORY, stroke=TURQ, lw=1.2 * k)
    line = WHITE if mono else IVORY
    draw(pdf, _LOGO_STEM, m, stroke=mono or LAPIS, lw=2.4 * k)
    if mono:
        draw(pdf, _LOGO_LEAF, m, fill=mono)
    else:
        # ilovadagidek feruza → lojuvard gradient (barg chap-yuqorisidan o'ng-pastiga)
        from fpdf.pattern import LinearGradient

        (gx1, gy1), (gx2, gy2) = ap(m, 26, 10), ap(m, 52, 46)
        with pdf.use_pattern(LinearGradient(gx1, gy1, gx2, gy2, [TURQ, LAPIS])):
            draw(pdf, _LOGO_LEAF, m, fill="pattern")
    draw(pdf, _LOGO_VEIN, m, stroke=line, lw=1.8 * k)
    draw(pdf, _LOGO_VEIN2, m, stroke=line, lw=1.4 * k)
    if not mono:
        circle(pdf, x + 21.5 * k, y + 47 * k, 3 * k, fill=SAFFRON)
        draw(pdf, _LOGO_BUDSTEM, m, stroke=LAPIS, lw=1.4 * k)


# ------------------------------------------------------------------ barg belgisi (passport-panel.tsx: Leaf, 24 birlik)
_ICON_LEAF = "M4 20 C 3 11, 9 4, 20 3 C 21 13, 14 20, 4 20 Z"
_ICON_VEIN = "M5 19 C 9 14, 13 10, 17 6"


def leaf_icon(pdf, x, y, size, on):
    """To'ldirilgan bo'lim — yashil barg, to'ldirilmagan — bo'sh (kontur) barg."""
    m = chain(tr(x, y), sc(size / 24))
    k = size / 24
    if on:
        draw(pdf, _ICON_LEAF, m, fill=LEAF_ON, stroke=LEAF_ON, lw=1.8 * k)
        draw(pdf, _ICON_VEIN, m, stroke=WHITE, lw=1.3 * k)
    else:
        draw(pdf, _ICON_LEAF, m, stroke=tint(LEAF_OFF, 1.0, WHITE), lw=1.8 * k)
        draw(pdf, _ICON_VEIN, m, stroke=LEAF_OFF, lw=1.3 * k)


# ------------------------------------------------------------------ o'suvchi nihol (seedling.tsx, 100x110 birlik)
_SEED_LEAVES = [(50, 82, True, -18), (50, 70, False, 18), (50, 58, True, -24), (50, 46, False, 24), (50, 35, True, -30)]
_SEED_STEM = "M50 94 C 49 80, 52 66, 49 52 C 47 42, 51 32, 50 24"
_SEED_CURL = "M50 24 C 50 19, 54 17, 56 19 C 58 21, 56 24, 54 23"
_SEED_PETAL = "M50 22 C 46 16, 47 11, 50 9 C 53 11, 54 16, 50 22 Z"


def seedling(pdf, x, y, height, filled: list[bool]):
    """Nihol: har to'ldirilgan bo'lim uchun bitta yashil barg; hammasi to'lsa — tepada za'faron g'uncha. Rishton tuvagi."""
    k = height / 110
    base = chain(tr(x, y), sc(k))
    draw(pdf, _SEED_STEM, base, stroke=LAPIS, lw=2.6 * k)
    for i, (lx, ly, flip, r) in enumerate(_SEED_LEAVES):
        on = i < len(filled) and bool(filled[i])
        m = chain(base, tr(lx, ly), sc(-1 if flip else 1, 1), rot(r))
        if on:
            draw(pdf, _LEAF, m, fill=LEAF_ON, stroke=LEAF_ON, lw=1.6 * k)
            draw(pdf, _VEIN, m, stroke=IVORY, lw=1.0 * k)
        else:
            draw(pdf, _LEAF, m, stroke=LEAF_OFF, lw=1.6 * k)
    if filled and all(filled) and len(filled) >= 5:
        for d in (0, 72, 144, 216, 288):
            draw(pdf, _SEED_PETAL, chain(base, tr(50, 22), rot(d), tr(-50, -22)), fill=SAFFRON)
        circle(pdf, x + 50 * k, y + 22 * k, 3 * k, fill=TERRA)
    else:
        draw(pdf, _SEED_CURL, base, stroke=LAPIS, lw=2 * k)
    poly(pdf, [ap(base, 30, 92), ap(base, 70, 92), ap(base, 65, 108), ap(base, 35, 108)], fill=TERRA)
    poly(pdf, [ap(base, 28, 90), ap(base, 72, 90), ap(base, 72, 95), ap(base, 28, 95)], fill=LAPIS)
    poly(pdf, [ap(base, px, py) for px, py in ((38, 100), (42, 97), (46, 100), (50, 97), (54, 100), (58, 97), (62, 100))],
         stroke=TURQ, lw=1.4 * k, closed=False)


# ------------------------------------------------------------------ katakcha (checklist)
def checkbox(pdf, x, y, s=3.8, color=TEXT):
    """Chop etib qo'lda belgilash uchun bo'sh katakcha."""
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.3)
    pdf.set_fill_color(*WHITE)
    pdf.rect(x, y, s, s, style="DF", round_corners=True, corner_radius=0.6)


def check_mark(pdf, x, y, s, color=LEAF_ON, lw=0.45):
    poly(pdf, [(x + s * 0.18, y + s * 0.52), (x + s * 0.42, y + s * 0.76), (x + s * 0.84, y + s * 0.26)],
         stroke=color, lw=lw, closed=False)


# ------------------------------------------------------------------ QR kod
def qr(pdf, x, y, size, data, dark=TEXT, quiet=4):
    """QR kod — vektor kvadratchalar (segno). Atrofida oq "tinch zona" (skanerlash uchun)."""
    import segno

    q = segno.make(data, error="m", micro=False)
    rows = [list(r) for r in q.matrix]
    n = len(rows)
    mod = size / (n + 2 * quiet)
    pdf.set_fill_color(*WHITE)
    pdf.rect(x, y, size, size, style="F", round_corners=True, corner_radius=1.2)
    pdf.set_fill_color(*dark)
    for ri, row in enumerate(rows):
        ci = 0
        while ci < n:
            if row[ci]:
                start = ci
                while ci < n and row[ci]:
                    ci += 1
                # qo'shni modullar orasida ingichka oq chiziq qolmasin — ozgina ustma-ust
                pdf.rect(x + (quiet + start) * mod, y + (quiet + ri) * mod, (ci - start) * mod + 0.02, mod + 0.02, style="F")
            else:
                ci += 1
    return q.version


# ------------------------------------------------------------------ Novda AI muhri
def _rough_ring(pdf, cx, cy, r, rng, lw, color, amp=0.012, n=160):
    """Chetlari ozgina notekis aylana (qo'lda bosilgan siyoh izi)."""
    ph = [rng.uniform(0, 2 * math.pi) for _ in range(4)]
    fr = (3, 5, 9, 14)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        j = sum(math.sin(f * a + p) / (k + 1) for k, (f, p) in enumerate(zip(fr, ph)))
        rr = r * (1 + amp * j * 0.55)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    poly(pdf, pts, stroke=color, lw=lw)


def seal(pdf, cx, cy, r, *, doc_no: str, date_s: str, ring_text: str, color=TERRA, angle=-4.0,
         font=("NotoB", ""), seed: str = "novda", opacity=0.9):
    """Dumaloq "Novda AI" muhri — faqat brend belgisi (gerb, davlat yoki idora nomi yo'q).

    Tashqi halqa — girih yulduzlari, halqa bo'ylab aylana yozuv, markazda islimiy barg, ichki qatorda hujjat raqami va sana.
    Biroz qiyshaygan (angle), shaffof, chetlari notekis — lekin toza va o'qiladigan.
    """
    rng = random.Random(seed)
    ctx = pdf.local_context(fill_opacity=opacity, stroke_opacity=opacity) if opacity < 1 else nullcontext()
    with pdf.rotation(angle, cx, cy), ctx:
        _rough_ring(pdf, cx, cy, r, rng, 0.75, color)
        _rough_ring(pdf, cx, cy, r - 0.95, rng, 0.22, color, amp=0.008)
        # girih halqasi: yulduz — romb — yulduz ...
        rm = r - 2.75
        n = 26
        for i in range(n):
            a = 2 * math.pi * i / n - math.pi / 2
            px, py = cx + rm * math.cos(a), cy + rm * math.sin(a)
            if i % 2 == 0:
                poly(pdf, star_pts(px, py, 1.15, 0.62, 8, a - math.pi / 8), fill=color)
            else:
                s = 0.75
                poly(pdf, [(px + s * math.cos(a), py + s * math.sin(a)), (px - s * 0.55 * math.sin(a), py + s * 0.55 * math.cos(a)),
                           (px - s * math.cos(a), py - s * math.sin(a)), (px + s * 0.55 * math.sin(a), py - s * 0.55 * math.cos(a))],
                     stroke=color, lw=0.2)
        _rough_ring(pdf, cx, cy, r - 4.55, rng, 0.3, color, amp=0.006)
        # aylana yozuv (yuqori qismda, soat yo'nalishida)
        pdf.set_font(font[0], font[1], 7.4)
        pdf.set_text_color(*color)
        base_r = r - 8.25
        cap = 7.4 * 0.3528 * 0.714
        mid_r = base_r + cap / 2
        widths = [pdf.get_string_width(ch) for ch in ring_text]
        span = math.radians(292)
        gap = (span * mid_r - sum(widths)) / max(1, len(ring_text) - 1)
        total = sum(widths) + gap * (len(ring_text) - 1)
        theta = -total / 2 / mid_r
        for ch, w in zip(ring_text, widths):
            t_c = theta + (w / 2) / mid_r
            px, py = cx + base_r * math.sin(t_c), cy - base_r * math.cos(t_c)
            with pdf.rotation(-math.degrees(t_c), px, py):
                pdf.text(px - w / 2, py, ch)
            theta += (w + gap) / mid_r
        # pastki bo'shliqda kichik girih yulduzi
        girih_star(pdf, cx, cy + mid_r, 1.35, color)
        _rough_ring(pdf, cx, cy, r - 10.9, rng, 0.3, color, amp=0.006)
        # markaz: islimiy barg (logotip bargi)
        k = 0.215 * r / 22
        m = chain(tr(cx - 36 * k, cy - 4.2 - 33 * k), sc(k))
        draw(pdf, _LOGO_LEAF, m, fill=color)
        draw(pdf, _LOGO_VEIN, m, stroke=IVORY, lw=1.8 * k)
        draw(pdf, _LOGO_VEIN2, m, stroke=IVORY, lw=1.4 * k)
        draw(pdf, _LOGO_STEM, m, stroke=color, lw=2.4 * k)
        # ichki qator: hujjat raqami va sana
        pdf.set_font(font[0], font[1], 5.9)
        w = pdf.get_string_width(doc_no)
        pdf.text(cx - w / 2, cy + 4.9, doc_no)
        pdf.set_font(font[0], font[1], 5.5)
        w = pdf.get_string_width(date_s)
        pdf.text(cx - w / 2, cy + 7.5, date_s)
        # siyoh izi: mayda bo'shliqlar va bosim notekisligi (siyrak — yozuv o'qiladi)
        for _ in range(int(r * 9)):
            a = rng.uniform(0, 2 * math.pi)
            rr = r * math.sqrt(rng.uniform(0, 1)) * 1.02
            circle(pdf, cx + rr * math.cos(a), cy + rr * math.sin(a), rng.uniform(0.05, 0.22), fill=IVORY,
                   fill_op=rng.uniform(0.5, 0.9))
        for _ in range(4):
            a = rng.uniform(0, 2 * math.pi)
            rr = r * rng.uniform(0.2, 0.9)
            circle(pdf, cx + rr * math.cos(a), cy + rr * math.sin(a), rng.uniform(2.0, 4.5), fill=IVORY, fill_op=0.16)
    pdf.set_text_color(*TEXT)
