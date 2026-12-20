"""Dorixona pasporti hujjatlari: hujjat raqami (NV-2026-000123), QR havolasi va pasport nusxasi.

PDF yaratilganda pasportning biznes qismi (joy, bino, litsenziya belgilari, xarajat, assortiment) data/passport_docs
ichiga saqlanadi — QR kod skanerlansa ilova shu nusxani ochadi. Shaxsiy ma'lumot (ism, JShShIR) SAQLANMAYDI.
Havola taxmin qilib bo'lmaydigan kalit (k=...) bilan himoyalangan: raqamni bilgan boshqa odam ocha olmaydi.
Havolaning boshi .env'dagi APP_PUBLIC_URL dan olinadi (serverga chiqqanda o'zi to'g'ri manzilni ko'rsatadi).
"""
from __future__ import annotations

import hmac
import json
import math
import os
import re
import secrets
import threading
import time
from pathlib import Path

from app.config import settings

DOC_RE = re.compile(r"^NV-\d{4}-\d{6}$")
KEEP = ("location", "building", "license", "cost", "assortment", "staff", "budget", "notes")
MAX_BYTES = 200_000
SECTIONS = ("place", "building", "license", "cost", "assortment")
_lock = threading.Lock()


def _dir() -> Path:
    d = Path(os.environ.get("NOVDA_DOCS_DIR") or (settings.data_dir / "passport_docs"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def public_base() -> str:
    return (os.environ.get("APP_PUBLIC_URL") or settings.app_public_url or "http://localhost:8081").strip().rstrip("/")


def public_url(doc_no: str, token: str) -> str:
    return f"{public_base()}/p/{doc_no}?k={token}"


def _snapshot(passport: dict) -> dict:
    snap = {k: passport[k] for k in KEEP if k in passport}
    if len(json.dumps(snap, ensure_ascii=False)) > MAX_BYTES and isinstance(snap.get("cost"), dict):
        c = snap["cost"]
        snap["cost"] = {k: c.get(k) for k in ("totals", "missing", "inputs") if k in c}
    if len(json.dumps(snap, ensure_ascii=False)) > MAX_BYTES:
        snap.pop("notes", None)
    return snap


def issue(passport: dict, lang: str) -> dict:
    """Yangi hujjat raqami + kalit; pasport nusxasini saqlaydi. -> {doc_no, token, date, url}"""
    now = time.localtime()
    year = time.strftime("%Y", now)
    d = _dir()
    with _lock:
        cfile = d / "counter.json"
        try:
            cnt = json.loads(cfile.read_text("utf-8"))
        except (OSError, ValueError):
            cnt = {}
        n = int(cnt.get(year, 0)) + 1
        cnt[year] = n
        cfile.write_text(json.dumps(cnt), encoding="utf-8")
    doc_no = f"NV-{year}-{n:06d}"
    token = secrets.token_urlsafe(9)
    rec = {"doc_no": doc_no, "token": token, "created": time.strftime("%Y-%m-%dT%H:%M:%S", now), "lang": lang,
           "passport": _snapshot(passport or {})}
    (d / f"{doc_no}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return {"doc_no": doc_no, "token": token, "date": time.strftime("%d.%m.%Y", now), "url": public_url(doc_no, token)}


def get(doc_no: str, token: str | None) -> dict | None:
    """Kalit to'g'ri bo'lsa pasport nusxasi, aks holda None (raqam bor-yo'qligi ham oshkor qilinmaydi)."""
    if not doc_no or not DOC_RE.match(doc_no) or not token:
        return None
    f = _dir() / f"{doc_no}.json"
    try:
        rec = json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if not hmac.compare_digest(str(rec.get("token", "")), str(token)):
        return None
    return {k: rec.get(k) for k in ("doc_no", "created", "lang", "passport")}


def filled_sections(p: dict | None, license_total: int = 0) -> list[bool]:
    """Qaysi bo'lim to'ldirilgan (novda barglari) — ilovadagi app/src/lib/passport.ts: filledSections bilan bir xil qoida.
    Tartib: Joy, Bino, Litsenziya, Xarajat, Assortiment."""
    p = p or {}
    loc = p.get("location") or {}
    b = p.get("building") or {}
    checked = ((p.get("license") or {}).get("checked")) or []
    totals = ((p.get("cost") or {}).get("totals")) or None
    groups = ((p.get("assortment") or {}).get("groups")) or []
    return [
        bool(loc.get("district_id") or loc.get("label")),
        bool(b.get("type") and (b.get("area_m2") or b.get("type") == "own")),
        bool(checked and (license_total == 0 or len(checked) >= math.ceil(license_total / 2))),
        bool(isinstance(totals, dict) and (totals.get("initial") is not None or totals.get("monthly") is not None)),
        bool(groups),
    ]
