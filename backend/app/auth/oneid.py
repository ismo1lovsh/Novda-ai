"""OneID (Yagona identifikatsiya tizimi, id.egov.uz) — OAuth2 "authorization code" oqimi.

Sozlamalar faqat .env'dan:
    ONEID_CLIENT_ID      — OneID bergan login (client_id)
    ONEID_CLIENT_SECRET  — OneID bergan parol (client_secret)
    ONEID_REDIRECT_URI   — OneID'da ro'yxatdan o'tkazilgan qaytish manzili, masalan
                           http://localhost:8000/api/auth/oneid/callback
    ONEID_BASE_URL       — OneID SSO manzili (standart: https://sso.egov.uz)
    ONEID_SCOPE          — ixtiyoriy; berilmasa client_id ishlatiladi (ochiq misollardagidek)
Kalitlardan biri bo'sh bo'lsa — "Demo OneID" rejimi: to'qima test foydalanuvchi bilan.

Endpoint va parametrlar manbasi. Rasmiy integratsiya hujjati ochiq emas (OneID hamkorlarga ro'yxatdan
o'tganda beriladi). Quyidagilar ikkita ochiq manbada bir xil ko'rinadi:
  * Flask-OneID (PyPI, github.com/Odya-LLC/flask_oneid) — https://sso.egov.uz/sso/oauth/Authorization.do
  * github.com/begyy/id.egov.uz — xuddi shu yo'l (sso2.egov.uz:8443 test serverida)
    1) brauzer:  GET  {base}/sso/oauth/Authorization.do?response_type=one_code&client_id=..&redirect_uri=..&scope=..&state=..
    2) server:   POST {base}/sso/oauth/Authorization.do?grant_type=one_authorization_code&client_id=..&client_secret=..&code=..&redirect_uri=..
                 -> {"access_token": ..., ...}
    3) server:   POST {base}/sso/oauth/Authorization.do?grant_type=one_access_token_identify&client_id=..&client_secret=..&access_token=..&scope=..
                 -> {"valid", "pin", "user_id", "full_name", "first_name", "sur_name", "mid_name", "birth_date",
                     "birth_place", "gd", "natn", "ctzn", "per_adr", "tin", "mob_phone_no", "email", "pport_no",
                     "pport_issue_date", "pport_expr_date", "pport_issue_place", "user_type", "sess_id", "ret_cd",
                     "legal_info"}
TODO(oneid): rasmiy hujjat bilan solishtirish kerak bo'lgan joylar:
  - parametrlar query'da yuboriladimi yoki form-body'da (ochiq misollar query'da yuboradi — shunday qoldirildi);
  - "id.egov.uz" yangi domeni uchun yo'l o'zgarganmi (standart ONEID_BASE_URL — sso.egov.uz);
  - sessiyani yopish (logout) grant turi — ochiq manbada topilmadi, shuning uchun chaqirilmaydi;
    access_token saqlanmaydi, foydalanuvchi ma'lumoti olingach darhol tashlanadi;
  - "gd" (jins) qiymatlari va "birth_date" formati (hujjatda tasdiqlash kerak — o'zgartirmasdan uzatiladi);
  - xato javob formati (hozir: HTTP status != 200 yoki access_token yo'qligi xato deb olinadi).

Maxfiylik:
  - JShShIR (pin) hech qachon logga yozilmaydi va serverda saqlanmaydi. Server uni faqat bir martalik chipta
    ichida (xotirada, 2 daqiqa) ushlab turadi va ilovaga bir marta beradi.
  - Ilova uni faqat qurilmada saqlaydi (telefonda — shifrlangan SecureStore) va ekranda niqoblangan ko'rsatadi.
  - Claude'ga (AI) shaxsiy ma'lumot umuman yuborilmaydi — faqat viloyat, tuman va biznes bosqichi.
"""
from __future__ import annotations

import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlencode, urlparse

log = logging.getLogger("novda.oneid")

AUTH_PATH = "/sso/oauth/Authorization.do"
STATE_TTL = 600     # OneID sahifasida 10 daqiqagacha
TICKET_TTL = 120    # ilova chiptani 2 daqiqa ichida almashtirishi kerak

# To'qima test foydalanuvchi (demo). JShShIR ataylab soxta: 3 + o'n uchta nol — haqiqiy shaxsga tegishli emas.
DEMO_USER = {
    "user_id": "demo.user",
    "first_name": "Demo",
    "sur_name": "Foydalanuvchi",
    "mid_name": "Sinovovich",
    "full_name": "FOYDALANUVCHI DEMO SINOVOVICH",
    "pin": "30000000000000",
    "birth_date": "1990-01-01",
    "gd": None,
    "ctzn": "O'ZBEKISTON",
    "natn": None,
    "per_adr": "Toshkent shahri (namuna)",
    "mob_phone_no": "998900000000",
    "email": "demo@example.uz",
    "tin": None,
    "user_type": "I",
}

# Ilovaga beriladigan maydonlar (OneID nomi -> ilova nomi)
FIELDS = {
    "user_id": "user_id", "first_name": "first_name", "sur_name": "last_name", "mid_name": "middle_name",
    "full_name": "full_name", "birth_date": "birth_date", "birth_place": "birth_place", "gd": "gender",
    "ctzn": "citizenship", "natn": "nationality", "per_adr": "address", "mob_phone_no": "phone", "email": "email",
    "tin": "tin", "user_type": "user_type",
}


@dataclass(frozen=True)
class OneIDConfig:
    client_id: str
    client_secret: str
    redirect_uri: str
    base_url: str
    scope: str

    @classmethod
    def from_env(cls) -> "OneIDConfig":
        e = lambda k, d="": os.environ.get(k, d).strip()  # noqa: E731
        cid = e("ONEID_CLIENT_ID")
        return cls(client_id=cid, client_secret=e("ONEID_CLIENT_SECRET"), redirect_uri=e("ONEID_REDIRECT_URI"),
                   base_url=(e("ONEID_BASE_URL") or "https://sso.egov.uz").rstrip("/"), scope=e("ONEID_SCOPE") or cid)

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.redirect_uri)

    @property
    def endpoint(self) -> str:
        return self.base_url + AUTH_PATH


def mask_pin(pin: str | None) -> str | None:
    """JShShIR niqobi: 30000000000045 -> 3***********45."""
    if not pin:
        return None
    s = "".join(ch for ch in str(pin) if ch.isdigit())
    if len(s) < 4:
        return "*" * len(s)
    return s[0] + "*" * (len(s) - 3) + s[-2:]


def public_user(raw: dict, source: str) -> dict:
    """OneID javobidan ilova profili. pin faqat shu yerda bir marta o'tadi (logga yozilmaydi)."""
    out = {app_key: raw.get(k) for k, app_key in FIELDS.items() if raw.get(k) not in (None, "")}
    pin = raw.get("pin")
    out["pin"] = str(pin) if pin else None
    out["pin_masked"] = mask_pin(pin)
    out["source"] = source
    out["demo"] = source == "demo"
    return out


class _TTLStore:
    def __init__(self, ttl: int):
        self.ttl = ttl
        self._d: dict[str, tuple[float, object]] = {}
        self._lock = threading.Lock()

    def put(self, value) -> str:
        key = secrets.token_urlsafe(24)
        with self._lock:
            self._gc()
            self._d[key] = (time.time() + self.ttl, value)
        return key

    def pop(self, key: str):
        with self._lock:
            self._gc()
            item = self._d.pop(key or "", None)
        return item[1] if item else None

    def _gc(self):
        now = time.time()
        for k in [k for k, (exp, _) in self._d.items() if exp < now]:
            self._d.pop(k, None)


_states = _TTLStore(STATE_TTL)
_tickets = _TTLStore(TICKET_TTL)


def safe_app_redirect(url: str | None) -> str | None:
    """Ochiq-yo'naltirish (open redirect) himoyasi: faqat ilova manzillari."""
    if not url:
        return None
    try:
        u = urlparse(url)
    except ValueError:
        return None
    if u.scheme in ("novda", "exp", "exps"):
        return url
    allowed = {"localhost", "127.0.0.1"} | {h.strip() for h in os.environ.get("ONEID_APP_HOSTS", "").split(",") if h.strip()}
    if u.scheme in ("http", "https") and u.hostname in allowed:
        return url
    return None


def status() -> dict:
    cfg = OneIDConfig.from_env()
    return {"mode": "oneid" if cfg.configured else "demo", "configured": cfg.configured,
            "base_url": cfg.base_url, "ready": True}


def start(app_redirect: str | None) -> dict:
    """1-qadam: OneID sahifasiga havola (yoki demo rejimi)."""
    cfg = OneIDConfig.from_env()
    target = safe_app_redirect(app_redirect)
    if not cfg.configured:
        return {"mode": "demo"}
    if not target:
        return {"mode": "oneid", "error": "bad_redirect"}
    state = _states.put(target)
    q = urlencode({"response_type": "one_code", "client_id": cfg.client_id, "redirect_uri": cfg.redirect_uri,
                   "scope": cfg.scope, "state": state})
    return {"mode": "oneid", "url": f"{cfg.endpoint}?{q}"}


def demo_ticket() -> str:
    return _tickets.put(public_user(DEMO_USER, "demo"))


def redeem(ticket: str) -> dict | None:
    """Ilova chiptani bir marta almashtiradi — ma'lumot serverdan o'chadi."""
    return _tickets.pop(ticket)


async def callback(code: str | None, state: str | None, error: str | None = None) -> tuple[str | None, str]:
    """2-3-qadam: kodni tokenga, tokenni foydalanuvchi ma'lumotiga almashtiradi.

    Qaytaradi: (ilovaga qaytish manzili yoki None, "ticket=..." yoki "error=...").
    """
    import httpx

    target = _states.pop(state or "")
    if not target:
        return None, "error=state"
    if error or not code:
        return target, "error=" + (error or "no_code")[:40]
    cfg = OneIDConfig.from_env()
    if not cfg.configured:
        return target, "error=not_configured"
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            r = await http.post(cfg.endpoint, params={
                "grant_type": "one_authorization_code", "client_id": cfg.client_id, "client_secret": cfg.client_secret,
                "code": code, "redirect_uri": cfg.redirect_uri})
            tok = r.json() if r.status_code == 200 else {}
            access = tok.get("access_token") if isinstance(tok, dict) else None
            if not access:
                log.warning("OneID: token olinmadi (HTTP %s)", r.status_code)
                return target, "error=token"
            r = await http.post(cfg.endpoint, params={
                "grant_type": "one_access_token_identify", "client_id": cfg.client_id,
                "client_secret": cfg.client_secret, "access_token": access, "scope": cfg.scope})
            data = r.json() if r.status_code == 200 else {}
    except (httpx.HTTPError, ValueError) as e:
        log.warning("OneID: so'rov xatosi (%s)", type(e).__name__)
        return target, "error=network"
    # access_token hech qayerda saqlanmaydi — shu funksiya tugashi bilan yo'qoladi
    if not isinstance(data, dict) or not data.get("pin") and not data.get("user_id"):
        log.warning("OneID: foydalanuvchi ma'lumoti kelmadi")
        return target, "error=identify"
    # TODO(oneid): "valid" maydonining aniq qiymatlari (true/"true") rasmiy hujjatda tasdiqlansin.
    if str(data.get("valid", "true")).lower() == "false":
        return target, "error=invalid"
    return target, "ticket=" + _tickets.put(public_user(data, "oneid"))
