"""Yangi "Dorixona pasporti" PDF ko'rinishi: fayl yaratiladi, sahifalar soni to'g'ri, o'zbek harflari buzilmagan,
muqova/muhr/QR ma'lumotlari, hujjat nusxasi (QR) va shaxsiy ma'lumot saqlanmasligi."""
import io
import json
import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.services import passport_docs, pdf_map
from app.services.pdf import render

OWNER = "Foydalanuvchi Demo Sinovovich"  # to'qima demo foydalanuvchi
FULL = {
    "location": {"district_id": "samarqand|shahar|Samarqand", "label": "1-shahar shifoxonasi yonida, Gagarin ko'chasi",
                 "lat": 39.666062, "lon": 66.9489062},
    "building": {"type": "rent", "area_m2": 60, "rent_month": 5000000},
    "license": {"checked": ["5a", "5b", "9a", "9b", "9v", "9g", "9d", "9e", "9j", "9z"]},
    "cost": {"totals": {"initial": 1, "monthly": 1},
             "inputs": {"renovation": 30000000, "equipment": 45000000, "qty_per_item": 10, "utilities": 1200000}},
    "assortment": {"groups": ["pain", "cardio", "vitamins"]},
    "staff": {"staff_count": 2, "salary": 4000000}, "budget": 250000000,
    "notes": "Oʻgʻil bolalar uchun vitaminlar va gʻamxoʻrlik mahsulotlari — shahar markazi.",
}
HALF = {"location": {"district_id": "samarqand|shahar|Samarqand", "label": "Registon atrofi"},
        "building": {"type": "rent", "area_m2": 45}, "license": {"checked": ["5a"]}}


@pytest.fixture(scope="module")
def client():
    from app import main
    with TestClient(main.app) as c:
        yield c


def _pdf(client, passport, lang="uz", owner=OWNER):
    r = client.post("/api/passport/pdf", json={"passport": passport, "lang": lang, "owner_name": owner, "charge": False})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF"
    return r.content, PdfReader(io.BytesIO(r.content))


def _texts(reader):
    return [p.extract_text() or "" for p in reader.pages]


def _doc_no(text):
    m = re.search(r"NV-\d{4}-\d{6}", text)
    assert m, "hujjat raqami topilmadi"
    return m.group(0)


def test_full_passport_pdf_pages_and_letters(client):
    raw, rd = _pdf(client, FULL)
    pages = _texts(rd)
    n = len(pages)
    assert 6 <= n <= 12
    # har sahifa pastida "Novda AI" va aniq "i / n" (jami sahifa soni to'g'ri)
    for i, t in enumerate(pages, 1):
        assert "Novda AI" in t
        assert re.search(rf"\b{i}\s*/\s*{n}\b", t), f"{i}-sahifada '{i} / {n}' yo'q"
    full = "\n".join(pages)
    # o'zbek harflari (oʻ, gʻ — U+02BB; o', g'; sh, ch) chiqarib olinganda ham butun
    for w in ("Oʻgʻil", "gʻamxoʻrlik", "qo'pol buzilish", "Viloyat o'rtachasi", "ko'chasi", "Shifoxonalar"):
        assert w in full, w
    # shrift PDF ichiga joylangan (boshqa kompyuterda ham harflar buzilmaydi)
    assert b"/FontFile2" in raw and b"NotoSans" in raw
    # muqova: sarlavha, ism (OneID), joy, sana; muqova va muhrdagi raqam bir xil
    assert "Dorixona pasporti" in pages[0] and OWNER in pages[0] and "Samarqand shahri" in pages[0]
    doc = _doc_no(pages[0])
    assert doc in pages[-1]
    # mundarija va bo'limlar
    assert "Mundarija" in pages[1] and "Rejangiz 5 bo'limdan 5 tasi tayyor" in pages[1]
    for s in ("Joy", "Bino", "Litsenziya talablari", "Xarajatlar", "Assortiment", "Manbalar"):
        assert s in full, s
    # mazmun o'zgarmagan: raqamlar va manbalar
    for s in ("561 600", "304", "5,41", "880 000", "4 400 000", "lex.uz", "siat.stat.uz", "Xarajat tarkibi",
              "Dori zaxirasi tafsiloti", "500 m radiusda", "© OpenStreetMap contributors"):
        assert s in full, s
    # oxirgi sahifa: nihol qatori, imzo joyi, muhr izohi
    last = pages[-1]
    for s in ("Tadbirkor imzosi", "Sana", "Rasmiy hujjat emas", "Skanerlang"):
        assert s in last, s


def test_half_passport_pdf(client):
    _, rd = _pdf(client, HALF)
    pages = _texts(rd)
    n = len(pages)
    assert all(re.search(rf"\b{i}\s*/\s*{n}\b", t) for i, t in enumerate(pages, 1))
    full = "\n".join(pages)
    assert "Rejangiz 5 bo'limdan 2 tasi tayyor" in full
    assert "To'ldirilmagan" in full and "to'ldirilmagan" in full
    assert "Registon atrofi" in full


def test_pdf_ru_cyrillic(client):
    _, rd = _pdf(client, FULL, lang="ru")
    full = "\n".join(_texts(rd))
    assert "Паспорт аптеки" in full and "Содержание" in full and "Не является официальным" in full


def test_doc_snapshot_for_qr_has_no_personal_data(client):
    _, rd = _pdf(client, FULL)
    doc = _doc_no(rd.pages[0].extract_text())
    f = Path(os.environ["NOVDA_DOCS_DIR"]) / f"{doc}.json"
    rec = json.loads(f.read_text("utf-8"))
    assert OWNER not in f.read_text("utf-8")  # ism saqlanmaydi
    assert "pin" not in json.dumps(rec).lower()
    ok = client.get(f"/api/passport/doc/{doc}", params={"k": rec["token"]})
    assert ok.status_code == 200
    assert ok.json()["passport"]["location"]["district_id"] == "samarqand|shahar|Samarqand"
    assert "token" not in ok.json()
    assert client.get(f"/api/passport/doc/{doc}", params={"k": "notright"}).status_code == 404
    assert client.get(f"/api/passport/doc/{doc}").status_code == 404
    assert client.get("/api/passport/doc/../../etc", params={"k": rec["token"]}).status_code == 404


def test_qr_url_uses_app_public_url(monkeypatch):
    monkeypatch.setenv("APP_PUBLIC_URL", "https://novda.example.uz/")
    d = passport_docs.issue({"location": {"district_id": "x"}}, "uz")
    assert d["url"] == f"https://novda.example.uz/p/{d['doc_no']}?k={d['token']}"
    assert re.fullmatch(r"NV-\d{4}-\d{6}", d["doc_no"])
    d2 = passport_docs.issue({}, "uz")
    assert int(d2["doc_no"][-6:]) == int(d["doc_no"][-6:]) + 1  # ketma-ket raqam


def test_filled_sections_matches_app_rule():
    f = passport_docs.filled_sections
    assert f({}, 17) == [False] * 5
    assert f(FULL, 17) == [True] * 5
    assert f(HALF, 17) == [True, True, False, False, False]
    assert f({"building": {"type": "own"}}, 17)[1] is True
    assert f({"license": {"checked": ["a"] * 8}}, 17)[2] is False  # 17 dan kamida 9 tasi kerak
    assert f({"license": {"checked": ["a"] * 9}}, 17)[2] is True


def test_render_without_plan_meta_and_cost_report(engine, store):
    # plan'da hujjat raqami/QR bo'lmasa ham (to'g'ridan-to'g'ri chaqiruv) PDF chiqadi
    plan = {"label": None, "building": {}, "checklist": [], "license_doc": {}, "groups": []}
    pdf = render({"initial": [], "monthly": [], "location": {}}, "uz", plan=plan)
    rd = PdfReader(io.BytesIO(pdf))
    assert len(rd.pages) >= 4
    assert "To'ldirilmagan" in "".join(p.extract_text() for p in rd.pages)


def test_basemap_from_tiles_and_fallback():
    from PIL import Image

    def ok(z, x, y, online):
        return Image.new("RGB", (256, 256), (200, 220, 240))

    img = pdf_map.basemap(39.666, 66.949, 600, 400, 15, fetch=ok)
    assert img is not None and img.size == (600, 400)
    calls = []

    def missing(z, x, y, online):
        calls.append(online)
        return None

    assert pdf_map.basemap(39.666, 66.949, 600, 400, 15, fetch=missing) is None  # fonsiz sxema chiziladi
    assert calls and not any(calls)  # testlarda tarmoq o'chiq (NOVDA_MAP_TILES=0)
