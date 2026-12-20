"""Dorixona pasporti (litsenziya ro'yxati, PDF) va kirish (OneID / demo)."""
import asyncio
import logging
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.auth import oneid


@pytest.fixture(scope="module")
def client():
    from app import main
    with TestClient(main.app) as c:
        yield c


ONEID_ENV = ("ONEID_CLIENT_ID", "ONEID_CLIENT_SECRET", "ONEID_REDIRECT_URI", "ONEID_BASE_URL", "ONEID_SCOPE")


@pytest.fixture()
def no_oneid(monkeypatch):
    for k in ONEID_ENV:
        monkeypatch.delenv(k, raising=False)


@pytest.fixture()
def with_oneid(monkeypatch):
    monkeypatch.setenv("ONEID_CLIENT_ID", "novda_test")
    monkeypatch.setenv("ONEID_CLIENT_SECRET", "s3cret")
    monkeypatch.setenv("ONEID_REDIRECT_URI", "http://localhost:8000/api/auth/oneid/callback")
    monkeypatch.setenv("ONEID_BASE_URL", "https://sso.example.test")
    monkeypatch.delenv("ONEID_SCOPE", raising=False)


# ---------------------------------------------------------------- litsenziya ro'yxati
def test_checklist_from_lex(client):
    j = client.get("/api/license/checklist").json()
    ids = [it["id"] for it in j["items"]]
    assert ids[:2] == ["5a", "5b"]
    assert ids[2:] == ["9a", "9b", "9v", "9g", "9d", "9e", "9j", "9z", "9i", "9y", "9k", "9l", "9m", "9n", "9o"]
    assert j["url"].startswith("https://lex.uz/docs/")
    by = {it["id"]: it for it in j["items"]}
    assert by["9a"]["critical"] and by["9g"]["critical"] and not by["9k"]["critical"]
    assert "videoga yozib olish" in by["9y"]["text"]
    assert all(it["article"].startswith("29-ilova") for it in j["items"])


def test_checklist_ru_falls_back_to_uz(client):
    j = client.get("/api/license/checklist", params={"lang": "ru"}).json()
    assert j["items"] and j["lang_note"]


# ---------------------------------------------------------------- pasport PDF
def test_passport_pdf(client):
    pp = {"location": {"district_id": "samarqand|shahar|Samarqand", "label": "Shifoxona yonida", "lat": 39.666062, "lon": 66.9489062},
          "building": {"type": "rent", "area_m2": 60, "rent_month": 5000000}, "license": {"checked": ["5a"]},
          "assortment": {"groups": ["pain", "nonexistent"]}, "staff": {"staff_count": 2, "salary": 4000000}}
    r = client.post("/api/passport/pdf", json={"passport": pp, "lang": "uz"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF" and len(r.content) > 10_000


def test_passport_pdf_empty(client):
    r = client.post("/api/passport/pdf", json={"passport": {}, "lang": "ru"})
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


# ---------------------------------------------------------------- kirish
def test_mask_pin():
    assert oneid.mask_pin("30000000000045") == "3***********45"
    assert oneid.mask_pin(None) is None
    assert len(oneid.mask_pin("30000000000045")) == 14


def test_safe_redirect():
    assert oneid.safe_app_redirect("http://localhost:8081/login")
    assert oneid.safe_app_redirect("exp://192.168.1.5:8081/--/login")
    assert oneid.safe_app_redirect("novda://login")
    assert oneid.safe_app_redirect("https://evil.example.com/steal") is None
    assert oneid.safe_app_redirect("javascript:alert(1)") is None


def test_demo_login_flow(client, no_oneid):
    st = client.get("/api/auth/status").json()
    assert st["mode"] == "demo" and not st["configured"]
    assert client.get("/api/auth/oneid/start", params={"app_redirect": "http://localhost:8081/login"}).json() == {"mode": "demo"}
    ticket = client.post("/api/auth/demo").json()["ticket"]
    u = client.post("/api/auth/redeem", json={"ticket": ticket}).json()["user"]
    assert u["demo"] and u["source"] == "demo"
    assert u["pin"] == "30000000000000" and u["pin_masked"] == "3***********00"
    assert u["first_name"] and u["last_name"]
    # chipta bir martalik
    assert client.post("/api/auth/redeem", json={"ticket": ticket}).status_code == 404
    assert client.post("/api/auth/logout").json() == {"ok": True}


def test_oneid_start_url(client, with_oneid):
    j = client.get("/api/auth/oneid/start", params={"app_redirect": "http://localhost:8081/login"}).json()
    u = urlparse(j["url"])
    q = parse_qs(u.query)
    assert u.netloc == "sso.example.test" and u.path == "/sso/oauth/Authorization.do"
    assert q["response_type"] == ["one_code"] and q["client_id"] == ["novda_test"] and q["scope"] == ["novda_test"]
    assert q["redirect_uri"] == ["http://localhost:8000/api/auth/oneid/callback"] and q["state"][0]
    assert "client_secret" not in q
    # begona manzilga qaytarish taqiqlangan
    bad = client.get("/api/auth/oneid/start", params={"app_redirect": "https://evil.example.com"}).json()
    assert bad.get("error") == "bad_redirect"
    # demo kirish haqiqiy rejimda o'chiq
    assert client.post("/api/auth/demo").status_code == 403


class _Resp:
    def __init__(self, data, status=200):
        self._d, self.status_code = data, status

    def json(self):
        return self._d


class _FakeHttp:
    calls: list = []

    def __init__(self, *a, **kw):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, params=None, **kw):
        _FakeHttp.calls.append(params)
        if params["grant_type"] == "one_authorization_code":
            assert params["code"] == "abc" and params["client_secret"] == "s3cret"
            return _Resp({"access_token": "tok-1", "token_type": "Bearer"})
        assert params["grant_type"] == "one_access_token_identify" and params["access_token"] == "tok-1"
        return _Resp({"valid": "true", "pin": "31234567890123", "user_id": "ali", "first_name": "ALI", "sur_name": "VALIYEV",
                      "mid_name": "SOBIROVICH", "full_name": "VALIYEV ALI SOBIROVICH", "birth_date": "1991-02-03",
                      "per_adr": "Toshkent", "mob_phone_no": "998901112233"})


def test_oneid_callback_flow(client, with_oneid, monkeypatch, caplog):
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", _FakeHttp)
    caplog.set_level(logging.DEBUG)
    j = client.get("/api/auth/oneid/start", params={"app_redirect": "http://localhost:8081/login"}).json()
    state = parse_qs(urlparse(j["url"]).query)["state"][0]
    r = client.get("/api/auth/oneid/callback", params={"code": "abc", "state": state}, follow_redirects=False)
    assert r.status_code == 302
    loc = r.headers["location"]
    assert loc.startswith("http://localhost:8081/login?ticket=")
    ticket = parse_qs(urlparse(loc).query)["ticket"][0]
    u = client.post("/api/auth/redeem", json={"ticket": ticket}).json()["user"]
    assert u["first_name"] == "ALI" and u["last_name"] == "VALIYEV" and u["middle_name"] == "SOBIROVICH"
    assert u["pin_masked"] == "3***********23" and not u["demo"] and u["source"] == "oneid"
    # JShShIR logga tushmaydi
    assert "31234567890123" not in caplog.text
    # state bir martalik
    r = client.get("/api/auth/oneid/callback", params={"code": "abc", "state": state}, follow_redirects=False)
    assert r.status_code == 400


def test_oneid_callback_error(client, with_oneid):
    j = client.get("/api/auth/oneid/start", params={"app_redirect": "http://localhost:8081/login"}).json()
    state = parse_qs(urlparse(j["url"]).query)["state"][0]
    r = client.get("/api/auth/oneid/callback", params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert r.status_code == 302 and "error=access_denied" in r.headers["location"]


def test_pin_never_reaches_claude(engine):
    """Chat so'roviga faqat viloyat/tuman/bosqich boradi — ChatRequest'da shaxsiy maydon yo'q."""
    from app.pipeline.agent import ChatRequest
    fields = set(ChatRequest.__dataclass_fields__)
    assert not fields & {"pin", "pinfl", "jshshir", "name", "first_name", "user"}
