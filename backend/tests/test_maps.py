"""Xarita: Yandex 3D (kalit bo'lsa) yoki zaxira Leaflet; panorama sahifasi; kalit javob va loglarda ko'rinmaydi."""
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FAKE = "0a1b2c3d-1111-4222-8333-444455556666"
STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


@pytest.fixture(scope="module")
def client():
    from app import main
    from app.llm import writer
    writer.__class__.available = property(lambda self: False)
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def with_key(monkeypatch):
    monkeypatch.setenv("YANDEX_MAPS_API_KEY", FAKE)
    from app.config import settings
    monkeypatch.setattr(settings, "data_mode", "online")
    return FAKE


def test_no_key_uses_leaflet_and_says_so(client):
    r = client.get("/map", params={"lat": 41.31, "lon": 69.28, "lang": "uz"})
    assert r.status_code == 200
    assert "/static/vendor/leaflet/leaflet.js" in r.text
    assert 'window.NOVDA_FALLBACK = "nokey"' in r.text and "window.NOVDA_PANO = false" in r.text
    assert "Yandex 3D xaritasi ulanmagan" in r.text
    assert r.headers["cache-control"] == "no-store"
    cfg = client.get("/api/map/config").json()
    assert cfg == {"engine": "leaflet", "reason": "nokey", "panorama": False, "lang": "ru_RU"}
    p = client.get("/pano", params={"lat": 41.31, "lon": 69.28})
    assert '"key": ""' in p.text and '"reason": "nokey"' in p.text


def test_key_serves_yandex_3d(client, with_key):
    r = client.get("/map", params={"district_id": "x", "lat": 41.31, "lon": 69.28})
    assert r.status_code == 200
    html = r.text
    assert "https://api-maps.yandex.ru/v3/" in html
    assert f'"key": "{FAKE}"' in html and '"lang": "ru_RU"' in html
    assert "leaflet.js" not in html
    for must in ("mouseTilt", "pinchRotate", "TILT = 50 * DEG", "circleRing(lat, lon, 1000)", "circleRing(lat, lon, 500)",
                 "Ko'chadan ko'rish", "/api/map/points", "tumanNote", "fallback(\"load\")"):
        assert must in html, must
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    cfg = client.get("/api/map/config").json()
    assert cfg["engine"] == "yandex" and cfg["panorama"] is True
    # kalit faqat xarita sahifasida; API javoblarida yo'q
    assert FAKE not in client.get("/api/map/config").text
    assert FAKE not in client.get("/api/health").text


def test_client_fallback_to_leaflet(client, with_key):
    r = client.get("/map", params={"engine": "leaflet", "reason": "load", "lat": 41.3, "lon": 69.2})
    assert "leaflet.js" in r.text and 'window.NOVDA_FALLBACK = "load"' in r.text
    # panorama (2.1) xaritadan alohida: kalit bo'lsa zaxira xaritada ham tugma chiqadi
    assert "window.NOVDA_PANO = true" in r.text and "pano-btn" in r.text
    assert FAKE not in r.text
    bad = client.get("/map", params={"engine": "leaflet", "reason": "<script>alert(1)</script>"})
    assert "window.NOVDA_FALLBACK = null" in bad.text and "alert(1)" not in bad.text


def test_pano_page_uses_js_api_21(client, with_key):
    r = client.get("/pano", params={"lat": 41.31, "lon": 69.28, "name": "Dorixona"})
    html = r.text
    assert "https://api-maps.yandex.ru/2.1/" in html and f'"key": "{FAKE}"' in html
    assert "ymaps.panorama.locate" in html or "panorama.locate(" in html
    assert "Bu joy uchun panorama yo'q." in html and "Для этого места панорамы нет." in html


def test_offline_and_bad_key(client, monkeypatch):
    from app.config import settings
    monkeypatch.setenv("YANDEX_MAPS_API_KEY", FAKE)
    monkeypatch.setattr(settings, "data_mode", "offline")
    assert client.get("/api/map/config").json()["reason"] == "offline"
    r = client.get("/map")
    assert 'window.NOVDA_FALLBACK = "offline"' in r.text and FAKE not in r.text
    assert FAKE not in client.get("/pano", params={"lat": 41, "lon": 69}).text
    monkeypatch.setattr(settings, "data_mode", "online")
    monkeypatch.setenv("YANDEX_MAPS_API_KEY", 'abc"</script><script>x')
    assert client.get("/api/map/config").json() == {"engine": "leaflet", "reason": "badkey", "panorama": False, "lang": "ru_RU"}
    assert "</script><script>x" not in client.get("/map").text


def test_unsupported_lang_falls_back(monkeypatch):
    from app.services import maps
    monkeypatch.setenv("YANDEX_MAPS_LANG", "uz_UZ")
    from app.config import Settings
    monkeypatch.setattr(maps, "settings", Settings())
    assert maps.lang() == "ru_RU"


def test_key_not_logged(client, with_key, caplog):
    caplog.set_level(logging.DEBUG)
    client.get("/map", params={"lat": 41.31, "lon": 69.28})
    client.get("/pano", params={"lat": 41.31, "lon": 69.28})
    client.get("/api/map/config")
    assert FAKE not in caplog.text


def test_static_pages_respect_yandex_terms():
    """Yandex shartlari: logotip, mualliflik yozuvi va «Kartalarda ochish» yopilmaydi; panorama faqat Yandex xaritasi bilan."""
    m = (STATIC / "map3d.html").read_text(encoding="utf-8")
    assert "copyrights: false" not in m and "distribution: false" not in m
    assert "suppressMapOpenBlock: true" not in (STATIC / "pano.html").read_text(encoding="utf-8")
    # OSM nuqtalari uchun atributsiya Yandex xaritasida ham bor
    assert "© OpenStreetMap" in m


def test_chain_3d_then_21_then_leaflet(client, with_key):
    """3.0 ochilmasa sahifa o'zi 2.1 ga (engine=y21), 2.1 ham ochilmasa Leaflet'ga o'tadi."""
    m3 = client.get("/map", params={"lat": 41.31, "lon": 69.28}).text
    assert 'q.set("engine", "y21")' in m3
    r = client.get("/map", params={"engine": "y21", "lat": 41.31, "lon": 69.28, "lang": "uz"})
    html = r.text
    assert "https://api-maps.yandex.ru/2.1/" in html and "coordorder=longlat" in html
    assert f'"key": "{FAKE}"' in html and "v3/" not in html
    for must in ("ym.Circle([[lon, lat], 1000]", "ym.Circle([[lon, lat], 500]", "ObjectManager", "Ko'chadan ko'rish",
                 'version: "2.1"', 'q.set("engine", "leaflet")', "/api/map/points"):
        assert must in html, must
    assert "suppressMapOpenBlock: true" not in html
    assert r.headers["cache-control"] == "no-store"


def test_y21_without_key_is_leaflet(client):
    r = client.get("/map", params={"engine": "y21"})
    assert "leaflet.js" in r.text and 'window.NOVDA_FALLBACK = "nokey"' in r.text
