"""PDF uchun statik mini xarita — ilovadagi xaritaning o'zi: OpenStreetMap foni, tanlangan nuqta, 500 m va 1 km doiralar,
atrofdagi dorixonalar va shifoxonalar.

Fon plitkalari (tiles) ilovadagi Leaflet xaritasi bilan bir xil manbadan — tile.openstreetmap.org — olinadi va
data/cache/tiles ichida saqlanadi (keyingi safar internetsiz ham chiqadi). DATA_MODE=offline yoki NOVDA_MAP_TILES=0
bo'lsa tarmoqqa chiqilmaydi: faqat kesh, u ham bo'lmasa — fonsiz sxematik xarita (to'r, doiralar, nuqtalar).
Doiralar, nuqtalar va yozuvlar vektor bilan chiziladi — chop etilganda tiniq.
"""
from __future__ import annotations

import io
import logging
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

from app.config import settings
from app.services import pdf_art as art

log = logging.getLogger("novda.pdf_map")

TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
# OSM plitka siyosati ilovani aniq tanishtiruvchi User-Agent talab qiladi (foydalanuvchi haqida ma'lumot yo'q)
USER_AGENT = "NovdaAI/1.0 (pharmacy plan PDF; +https://www.openstreetmap.org/copyright)"
TILE = 256
NET_BUDGET_S = 8.0


def _tile_dir() -> Path:
    return settings.cache_dir / "tiles"


def tiles_online() -> bool:
    return os.environ.get("NOVDA_MAP_TILES", "1") != "0" and settings.data_mode != "offline"


def _world_px(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = TILE * (2 ** z)
    x = (lon + 180.0) / 360.0 * n
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return x, y


def m_per_px(lat: float, z: int) -> float:
    return 156543.03392 * math.cos(math.radians(lat)) / (2 ** z)


def _fetch(z: int, x: int, y: int, online: bool):
    from PIL import Image

    f = _tile_dir() / str(z) / str(x) / f"{y}.png"
    if f.exists():
        try:
            return Image.open(f).convert("RGB")
        except Exception:  # noqa: BLE001 — buzilgan kesh: qaytadan olamiz
            f.unlink(missing_ok=True)
    if not online:
        return None
    import httpx

    try:
        r = httpx.get(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": USER_AGENT}, timeout=4.0)
        if r.status_code != 200 or not r.content.startswith(b"\x89PNG"):
            return None
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.content)
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        log.info("xarita plitkasi olinmadi: %s", type(e).__name__)
        return None


def basemap(lat: float, lon: float, w_px: int, h_px: int, z: int, fetch=None):
    """Nuqta markazda bo'lgan w×h piksellik fon rasmi (PIL) yoki None (plitkalar yetishmasa)."""
    from PIL import Image

    fetch = fetch or _fetch
    online = tiles_online()
    cx, cy = _world_px(lat, lon, z)
    x0, y0 = cx - w_px / 2, cy - h_px / 2
    tx0, ty0 = int(x0 // TILE), int(y0 // TILE)
    tx1, ty1 = int((x0 + w_px) // TILE), int((y0 + h_px) // TILE)
    coords = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    img = Image.new("RGB", (w_px, h_px), art.SURFACE_ALT)
    got = {}
    # OSM siyosati: ko'pi bilan 2 ta parallel ulanish. Umumiy vaqt chegarasi — PDF kutib qolmasin.
    ex = ThreadPoolExecutor(max_workers=2)
    futs = {ex.submit(fetch, z, tx, ty, online): (tx, ty) for tx, ty in coords}
    done, _ = wait(futs, timeout=NET_BUDGET_S)
    ex.shutdown(wait=False, cancel_futures=True)
    for f in done:
        try:
            got[futs[f]] = f.result()
        except Exception:  # noqa: BLE001
            got[futs[f]] = None
    missing = sum(1 for c in coords if got.get(c) is None)
    if missing:
        return None
    for (tx, ty), t in got.items():
        img.paste(t, (int(round(tx * TILE - x0)), int(round(ty * TILE - y0))))
    return img


def _soften(img):
    """Fonni biroz ochroq va xiraroq qiladi: ustidagi doiralar va nuqtalar ajralib tursin, chop etishda siyoh kam ketsin."""
    from PIL import Image, ImageEnhance

    img = ImageEnhance.Color(img).enhance(0.75)
    return Image.blend(img, Image.new("RGB", img.size, art.IVORY), 0.22)


def _pin(pdf, x, y, s=1.0):
    """Tanlangan nuqta belgisi — lojuvard tomchi, ichida oq doira."""
    h = 6.2 * s
    w = 2.6 * s
    cmds = [("M", x, y), ("C", x - w * 0.35, y - h * 0.35, x - w, y - h * 0.55, x - w, y - h * 0.75),
            ("C", x - w, y - h * 1.05, x + w, y - h * 1.05, x + w, y - h * 0.75),
            ("C", x + w, y - h * 0.55, x + w * 0.35, y - h * 0.35, x, y), ("Z",)]
    art.draw(pdf, cmds, fill=art.LAPIS, stroke=art.WHITE, lw=0.35)
    art.circle(pdf, x, y - h * 0.75, w * 0.42, fill=art.WHITE)


def _ph_dot(pdf, x, y, r=0.95):
    art.circle(pdf, x, y, r, fill=art.PRIMARY, stroke=art.WHITE, lw=0.3)


def _health_mark(pdf, x, y, s=2.2):
    pdf.set_fill_color(*art.TERRA)
    pdf.set_draw_color(*art.WHITE)
    pdf.set_line_width(0.3)
    pdf.rect(x - s / 2, y - s / 2, s, s, style="DF", round_corners=True, corner_radius=0.4)
    pdf.set_draw_color(*art.WHITE)
    pdf.set_line_width(0.32)
    pdf.line(x - s * 0.27, y, x + s * 0.27, y)
    pdf.line(x, y - s * 0.27, x, y + s * 0.27)


def _label(pdf, x, y, text, font, size=6.4, color=art.TEXT):
    pdf.set_font(*font, size)
    w = pdf.get_string_width(text)
    pdf.set_fill_color(*art.WHITE)
    with pdf.local_context(fill_opacity=0.88):
        pdf.rect(x - 0.9, y - size * 0.3528 * 0.9, w + 1.8, size * 0.3528 * 1.25, style="F", round_corners=True, corner_radius=0.6)
    pdf.set_text_color(*color)
    pdf.text(x, y, text)


def draw_point_map(pdf, x, y, w, h, info: dict, fonts: dict, t: dict) -> bool:
    """Nuqta atrofidagi xarita. Qaytaradi: fon plitkalari chiqdimi (False — sxematik rejim)."""
    lat, lon = info["point"]
    z = 15
    mpp = m_per_px(lat, z)
    radius_mm = 0.39 * h                      # 1 km doira balandlikning ~78% ini egallaydi
    k = radius_mm / (1000.0 / mpp)            # mm / piksel
    w_px, h_px = int(round(w / k)), int(round(h / k))
    key = ("_img", w_px, h_px)
    if key in info:  # PDF ikki marta chiziladi (sahifalar sonini bilish uchun) — fon bir marta olinadi
        img = info[key]
    else:
        t0 = time.perf_counter()
        img = basemap(lat, lon, w_px, h_px, z, fetch=info.get("_fetch"))
        info[key] = img
        log.info("mini xarita foni: %s (%.1fs)", "bor" if img is not None else "yo'q", time.perf_counter() - t0)
    cxw, cyw = _world_px(lat, lon, z)

    def to_mm(la, lo):
        px, py = _world_px(la, lo, z)
        return x + w / 2 + (px - cxw) * k, y + h / 2 + (py - cyw) * k

    def m2mm(meters):
        return meters / mpp * k

    with pdf.rect_clip(x, y, w, h):
        if img is not None:
            pdf.image(_soften(img), x=x, y=y, w=w, h=h)
        else:
            pdf.set_fill_color(*art.SURFACE_ALT)
            pdf.rect(x, y, w, h, style="F")
            # 250 m qadamli to'r — masofani his qilish uchun
            step = m2mm(250)
            pdf.set_draw_color(*art.tint(art.MUTED, 0.18, art.SURFACE_ALT))
            pdf.set_line_width(0.15)
            gx = x + w / 2
            while gx > x:
                gx -= step
            while gx < x + w:
                pdf.line(gx, y, gx, y + h)
                gx += step
            gy = y + h / 2
            while gy > y:
                gy -= step
            while gy < y + h:
                pdf.line(x, gy, x + w, gy)
                gy += step
        cx, cy = x + w / 2, y + h / 2
        art.circle(pdf, cx, cy, m2mm(1000), fill=art.LAPIS, fill_op=0.05, stroke=art.LAPIS, lw=0.45, dash=(1.6, 1.0))
        art.circle(pdf, cx, cy, m2mm(500), fill=art.TURQ, fill_op=0.13, stroke=art.PRIMARY, lw=0.55)
        for hp in info.get("health") or []:
            hx, hy = to_mm(hp["lat"], hp["lon"])
            if x < hx < x + w and y < hy < y + h:
                _health_mark(pdf, hx, hy)
        for p in info.get("pharmacies") or []:
            px, py = to_mm(p["lat"], p["lon"])
            if x < px < x + w and y < py < y + h:
                _ph_dot(pdf, px, py)
        _pin(pdf, cx, cy)
        # doira yozuvlari (yuqori-o'ng tomonda)
        a = math.radians(-50)
        for meters, txt, col in ((500, "500 m", art.PRIMARY), (1000, "1 km", art.LAPIS)):
            rr = m2mm(meters)
            _label(pdf, cx + rr * math.cos(a) + 1.2, cy + rr * math.sin(a), txt, fonts["sb"], 6.4, col)
        # masshtab chizig'i (500 m)
        sb = m2mm(500)
        bx, by = x + 4, y + h - 5
        pdf.set_fill_color(*art.WHITE)
        with pdf.local_context(fill_opacity=0.85):
            pdf.rect(bx - 1.5, by - 4.2, sb + 3, 6.2, style="F", round_corners=True, corner_radius=0.8)
        pdf.set_draw_color(*art.TEXT)
        pdf.set_line_width(0.35)
        pdf.line(bx, by, bx + sb, by)
        pdf.line(bx, by - 0.9, bx, by + 0.4)
        pdf.line(bx + sb, by - 0.9, bx + sb, by + 0.4)
        pdf.set_font(*fonts["r"], 6)
        pdf.set_text_color(*art.TEXT)
        pdf.text(bx + sb / 2 - pdf.get_string_width("500 m") / 2, by - 1.4, "500 m")
        # atributsiya
        attr = "© OpenStreetMap contributors" if img is not None else t["map_no_tiles"]
        pdf.set_font(*fonts["r"], 5.4)
        aw = pdf.get_string_width(attr)
        pdf.set_fill_color(*art.WHITE)
        with pdf.local_context(fill_opacity=0.85):
            pdf.rect(x + w - aw - 2.6, y + h - 4.2, aw + 2.6, 4.2, style="F")
        pdf.set_text_color(*art.MUTED)
        pdf.text(x + w - aw - 1.3, y + h - 1.3, attr)
    pdf.set_draw_color(*art.BORDER)
    pdf.set_line_width(0.3)
    pdf.rect(x, y, w, h, style="D", round_corners=True, corner_radius=1.5)
    return img is not None


def draw_district_map(pdf, x, y, w, h, info: dict, fonts: dict, t: dict) -> bool:
    """Nuqta tanlanmagan bo'lsa: tuman chegarasi va undagi dorixonalar (vektor, internetsiz)."""
    geom = info.get("polygon")
    if not geom:
        return False
    rings = []
    if geom.get("type") == "Polygon":
        rings = [geom["coordinates"][0]]
    elif geom.get("type") == "MultiPolygon":
        rings = [p[0] for p in geom["coordinates"]]
    if not rings:
        return False
    xs = [c[0] for r in rings for c in r]
    ys = [c[1] for r in rings for c in r]
    lon0, lon1, lat0, lat1 = min(xs), max(xs), min(ys), max(ys)
    kx = math.cos(math.radians((lat0 + lat1) / 2))
    gw, gh = (lon1 - lon0) * kx, (lat1 - lat0)
    s = min((w - 8) / max(gw, 1e-9), (h - 8) / max(gh, 1e-9))
    ox = x + (w - gw * s) / 2
    oy = y + (h - gh * s) / 2

    def to_mm(la, lo):
        return ox + (lo - lon0) * kx * s, oy + (lat1 - la) * s

    pdf.set_fill_color(*art.WHITE)
    pdf.rect(x, y, w, h, style="F", round_corners=True, corner_radius=1.5)
    for r in rings:
        art.poly(pdf, [to_mm(c[1], c[0]) for c in r], fill=art.MINT, stroke=art.LAPIS, lw=0.4)
    for p in info.get("pharmacies") or []:
        px, py = to_mm(p["lat"], p["lon"])
        art.circle(pdf, px, py, 0.55, fill=art.PRIMARY)
    pdf.set_draw_color(*art.BORDER)
    pdf.set_line_width(0.3)
    pdf.rect(x, y, w, h, style="D", round_corners=True, corner_radius=1.5)
    pdf.set_font(*fonts["r"], 5.4)
    pdf.set_text_color(*art.MUTED)
    attr = t["map_district_note"]
    pdf.text(x + w - pdf.get_string_width(attr) - 1.5, y + h - 1.5, attr)
    return True
