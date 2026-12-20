"""Xarita dvigateli: Yandex (JS API 3.0 xarita + 2.1 panorama) yoki zaxira Leaflet.

Kalit faqat .env'dagi YANDEX_MAPS_API_KEY'dan olinadi. U brauzerga xarita sahifasi ichida beriladi
(JS API kaliti shunday ishlaydi), shuning uchun kalitni Yandex kabinetida HTTP Referer bilan cheklash kerak.
Serverning o'zi kalitni logga yozmaydi va API javoblarida qaytarmaydi.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..config import settings

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"

# Yandex kaliti UUID ko'rinishida; boshqa belgilar bo'lsa sahifaga qo'yilmaydi
_KEY_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_LANGS = {"ru_RU", "ru_UA", "uk_UA", "tr_TR", "en_RU", "en_US", "he_IL", "en_IL"}
REASONS = {"nokey", "badkey", "offline", "load"}


def _key() -> str:
    k = settings.yandex_maps_key
    return k if _KEY_RE.match(k or "") else ""


def lang() -> str:
    v = settings.yandex_maps_lang
    return v if v in _LANGS else "ru_RU"


def status() -> dict:
    """Qaysi xarita ochiladi. Kalitning o'zi bu javobda yo'q."""
    raw = settings.yandex_maps_key
    if settings.data_mode == "offline":
        return {"engine": "leaflet", "reason": "offline", "panorama": False}
    if not raw:
        return {"engine": "leaflet", "reason": "nokey", "panorama": False}
    if not _key():
        return {"engine": "leaflet", "reason": "badkey", "panorama": False}
    return {"engine": "yandex", "reason": None, "panorama": True}


_CACHE: dict[str, tuple[float, str]] = {}


def _read(name: str) -> str:
    """Sahifa shabloni (fayl o'zgarsa qayta o'qiladi)."""
    f = STATIC_DIR / name
    m = f.stat().st_mtime
    hit = _CACHE.get(name)
    if hit is None or hit[0] != m:
        hit = _CACHE[name] = (m, f.read_text(encoding="utf-8"))
    return hit[1]


def _inject(html: str, cfg: dict) -> str:
    js = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("__NOVDA_CFG__", js, 1)


def yandex_page() -> str:
    return _inject(_read("map3d.html"), {"key": _key(), "lang": lang()})


def yandex21_page() -> str:
    """Yandex JS API 2.1 xaritasi (2D): 3.0 ochilmaganda ishlatiladi."""
    return _inject(_read("map21.html"), {"key": _key(), "lang": lang()})


def pano_page() -> str:
    st = status()
    return _inject(_read("pano.html"), {"key": _key() if st["panorama"] else "", "lang": lang(), "reason": st["reason"]})


def leaflet_page(reason: str | None) -> str:
    """Zaxira Leaflet. Panorama (JS API 2.1) xaritadan alohida ishlaydi: kalit bo'lsa bu yerda ham tugma chiqadi."""
    html = _read("map.html")
    r = reason if reason in REASONS else None
    pano = bool(status()["panorama"])
    head = "<script>window.NOVDA_FALLBACK = " + json.dumps(r) + "; window.NOVDA_PANO = " + json.dumps(pano) + ";</script>"
    return html.replace("<head>", "<head>\n" + head, 1)
