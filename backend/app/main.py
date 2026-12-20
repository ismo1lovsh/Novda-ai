"""Novda AI — FastAPI server.

Ishga tushirish:  cd backend;  ..\\.venv\\Scripts\\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

Maxfiylik: so'rov tanasi (savol, profil qismi) logga yozilmaydi; serverga faqat javob uchun kerakli qism
(masalan, viloyat/tuman) keladi. Kalitlar faqat .env'dan o'qiladi.
"""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.auth import oneid
from app.config import TARIFFS, settings
from app.jsonutil import clean
from app.pipeline.agent import ChatAgent, ChatRequest
from app.pipeline.answer import Engine, Profile
from app.services import cost as cost_mod
from app.services import credits
from app.services import license as license_mod
from app.services import maps as maps_mod
from app.services import passport_docs
from app.services.pdf import render as render_pdf
from app.store import DataMissing, get_store
from app.voice.provider import VoiceUnavailable, get_provider

log = logging.getLogger("novda")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

_engine: Engine | None = None


_agent: ChatAgent | None = None


def engine() -> Engine:
    global _engine
    if _engine is None:
        try:
            _engine = Engine(get_store())
        except DataMissing as e:
            raise HTTPException(503, str(e)) from e
    return _engine


def agent() -> ChatAgent:
    global _agent
    if _agent is None:
        _agent = ChatAgent(engine())
    return _agent


async def _geo_refresher():
    while True:
        await asyncio.sleep(600)
        try:
            n = await asyncio.to_thread(engine().refresh_points)
            if n:
                log.info("geokod yangilandi: %d dorixona", n)
        except Exception as e:  # noqa: BLE001
            log.warning("geokod yangilash xatosi: %s", type(e).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        engine()
        log.info("Ma'lumotlar yuklandi. Model: %s; Claude kaliti: %s; rejim: %s", settings.model,
                 "bor" if settings.anthropic_key_present else "yo'q (shablon javoblar)", settings.data_mode)
    except HTTPException as e:
        log.error(e.detail)
    task = asyncio.create_task(_geo_refresher())
    yield
    task.cancel()


app = FastAPI(title="Novda AI", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
STATIC_DIR = __import__("pathlib").Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def J(o: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(clean(o), status_code=status)


# ------------------------------------------------------------------ modellar

class ProfileIn(BaseModel):
    """Profilning faqat biznes qismi (ism, JShShIR va boshqa shaxsiy ma'lumot serverga kelmaydi)."""
    region: str | None = None
    district_id: str | None = None
    stage: str | None = None  # idea | searching | preparing | open


class HistoryItem(BaseModel):
    role: str
    text: str = Field(default="", max_length=6000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    lang: str | None = None
    device_id: str | None = None
    profile: ProfileIn | None = None
    history: list[HistoryItem] = Field(default_factory=list, max_length=40)  # oxirgi xabarlar (eng ko'pi 20 tasi olinadi)
    passport: dict | None = None  # "Mening dorixonam" panelining qisqa holati
    point: list[float] | None = None  # [lat, lon] — xaritada bosilgan nuqta
    deep: bool = False
    voice: bool = False


class NearIn(BaseModel):
    """«Mening yonimda»: qurilma joylashuvi. Faqat hisob uchun — logga ham, bazaga ham yozilmaydi."""
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    radius: int = Field(default=1000, ge=100, le=2000)


class CostIn(BaseModel):
    device_id: str | None = None
    lang: str = "uz"
    region: str | None = None
    district_id: str | None = None
    address: str | None = None
    lat: float | None = None
    lon: float | None = None
    building: str | None = None  # own | rent | buy
    rent_month: float | None = None
    rent_per_m2: float | None = None
    buy_price: float | None = None
    area_m2: float | None = None
    renovation: float | None = None
    equipment: float | None = None
    staff_count: float | None = None
    salary: float | None = None
    groups: list[str] = []
    qty_per_item: float | None = None
    hours: str | None = None  # normal | 24/7
    utilities: float | None = None
    charge: bool = True


# ------------------------------------------------------------------ umumiy

@app.get("/api/health")
def health():
    e = engine()
    st = e.store
    return J({
        "ok": True, "model": settings.model, "llm": settings.anthropic_key_present, "data_mode": settings.data_mode,
        "auth": oneid.status()["mode"],
        "llm_active": agent().available,
        "voice": get_provider().status().__dict__, "maps": maps_mod.status(), "loaded_at": st.loaded_at,
        "rows": {k: int(len(v)) for k, v in st.frames.items() if not k.startswith("_")},
    })


@app.get("/api/meta")
def meta():
    e = engine()
    st = e.store
    m = st.frames.get("meta_tables")
    docs = st.frames.get("law_docs")
    return J({
        "tables": m.to_dict("records") if m is not None else [],
        "laws": docs.to_dict("records") if docs is not None else [],
        "geocode": st.geocode_summary(),
        "build": st.build_report.get("built_at"),
        "siat": st.build_report.get("siat"),
        "official": {k: v for k, v in e.official().items() if not k.endswith("_src")},
    })


@app.get("/api/tariffs")
def tariffs():
    return J({
        "tariffs": [{"id": t.id, "name": t.name, "price_uzs": t.price_uzs, "monthly_credits": t.monthly_credits,
                     "features": list(t.features), "popular": t.id == "novda"} for t in TARIFFS.values()],
        "costs": settings.credit_costs, "topup": {"credits": settings.topup_credits, "price_uzs": settings.topup_price_uzs},
        "payment": {"available": False, "providers": ["Click", "Payme"]},
        "demo_mode": settings.demo_mode,
    })


@app.get("/api/credits")
def get_credits(device_id: str):
    if not credits.valid_id(device_id):
        raise HTTPException(400, "device_id noto'g'ri")
    return J(credits.get(device_id))


class DemoIn(BaseModel):
    device_id: str
    tariff: str


@app.post("/api/credits/demo-activate")
def demo_activate(body: DemoIn):
    if not credits.valid_id(body.device_id):
        raise HTTPException(400, "device_id noto'g'ri")
    try:
        return J(credits.demo_activate(body.device_id, body.tariff))
    except PermissionError:
        raise HTTPException(403, "demo rejim o'chirilgan")
    except ValueError:
        raise HTTPException(400, "noma'lum tarif")


@app.post("/api/credits/topup")
def topup():
    return J({"ok": False, "message_uz": "Click va Payme orqali to'lov tez orada.",
              "message_ru": "Оплата через Click и Payme — скоро."}, 402)


# ------------------------------------------------------------------ chat

def _sse(obj: dict) -> str:
    return "data: " + json.dumps(clean(obj), ensure_ascii=False) + "\n\n"


async def _chat_events(body: ChatIn):
    profile = Profile(region=body.profile.region, district_id=body.profile.district_id) if body.profile else None
    point = (body.point[0], body.point[1]) if body.point and len(body.point) == 2 else None
    a = agent()
    # Kredit: har bir xabar — "simple" (+ovoz). Xarajat hisobi va chuqur qonun tahlili vosita ichida alohida yechiladi.
    kind = "simple"
    if not a.available:
        _i, ev = await asyncio.to_thread(engine().prepare, body.message, body.lang, profile, point, body.deep)
        kind = ev.credit_kind
    cost_n = credits.cost_of(kind, body.voice)
    acc = None
    if body.device_id and credits.valid_id(body.device_id):
        if kind == "law_deep" and not credits.allowed(body.device_id, "law_deep"):
            kind, cost_n = "law_short", credits.cost_of("law_short", body.voice)
        acc = credits.charge(body.device_id, cost_n)
        if not acc["ok"]:
            yield _sse({"type": "error", "code": "no_credits", "needed": cost_n, "balance": acc["balance"]})
            return
    req = ChatRequest(message=body.message, lang=body.lang, history=[h.model_dump() for h in body.history],
                      profile=profile, stage=body.profile.stage if body.profile else None, passport=body.passport,
                      point=point, device_id=body.device_id if acc else None, voice=body.voice, deep=body.deep)
    async for x in a.run(req):
        if x["type"] == "meta":
            x = {**x, "credit_kind": kind, "credits_charged": cost_n if acc else 0}
        elif x["type"] == "done":
            x = {**x, "credits": credits.get(body.device_id) if acc else None}
        yield _sse(x)


@app.post("/api/chat")
async def chat(body: ChatIn):
    return StreamingResponse(_chat_events(body), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/chat/sync")
async def chat_sync(body: ChatIn):
    events = []
    async for s in _chat_events(body):
        events.append(json.loads(s[6:]))
    out = {"text": "", "cards": [], "sources": [], "meta": None, "done": None, "error": None, "patches": []}
    for x in events:
        t = x["type"]
        if t == "delta":
            out["text"] += x["text"]
        elif t == "reset":
            out["text"] = ""
        elif t == "card":
            out["cards"].append(x["card"])
        elif t in ("sources",):
            out["sources"] = x["sources"]
        elif t == "project":
            out["patches"].append(x["patch"])
        elif t in ("meta", "done", "error"):
            out[t] = x
    return J(out)


# ------------------------------------------------------------------ qidiruv / ma'lumotnoma

@app.get("/api/drugs/search")
def drugs_search(q: str = Query(min_length=2, max_length=200), limit: int = 20):
    e = engine()
    ms = e.drugs.find(q)
    out = []
    for m in ms[:5]:
        rows = m.rows.sort_values("retail_uzs").head(limit)
        out.append({"query": m.query, "type": m.match_type, "name": m.name, "score": m.score, "total": int(len(m.rows)),
                    "rows": [e.drugs.row_public(r) for r in rows.to_dict("records")]})
    return J({"matches": out})


@app.get("/api/laws/search")
def laws_search(q: str = Query(min_length=2, max_length=300), lang: str | None = None, k: int = 5):
    e = engine()
    hits = e.laws.search(q, lang=lang, k=min(k, 10))
    return J({"hits": [{**h.chunk, "score": h.score} for h in hits]})


@app.get("/api/laws/article")
def law_article(doc_key: str, article: str, lang: str | None = None):
    e = engine()
    parts = e.laws.full_article(doc_key, article, lang)
    if not parts:
        raise HTTPException(404, "topilmadi")
    p0 = parts[0]
    return J({"doc_key": doc_key, "doc_title": p0["doc_title"], "doc_number": p0.get("doc_number"),
              "doc_date": p0.get("doc_date"), "article": article, "lang": p0["lang"], "url": p0["url"],
              "fetched_at": p0.get("fetched_at"), "text": "\n".join(p["text"] for p in parts)})


@app.get("/api/regions")
def regions():
    e = engine()
    d = e.store.df("districts")
    out = []
    for reg, g in d.groupby("region"):
        out.append({"region": reg, "districts": [
            {"district_id": r.district_id, "name": r.district, "pharmacies": int(r.pharmacies_count),
             "per_10k": r.pharmacies_per_10k, "center": [r.center_lat, r.center_lon]}
            for r in g.sort_values("district").itertuples()]})
    return J({"regions": out})


@app.get("/api/location/district")
def location_district(district_id: str | None = None, q: str | None = None, lat: float | None = None,
                      lon: float | None = None):
    e = engine()
    did = district_id
    if did is None and lat is not None and lon is not None:
        did = e.loc.district_of_point(lat, lon)
    if did is None and q:
        f = e.loc.find_districts(q)
        did = f[0].district_id if f else None
    if did is None:
        raise HTTPException(404, "tuman topilmadi")
    st = e.loc.district_stats(did)
    nb = [e.loc.district_stats(n) for n in e.loc.neighbor_ids(did)]
    point = (lat, lon) if lat is not None and lon is not None else None
    return J({"stats": st, "neighbors": [{k: s.get(k) for k in ("district_id", "district", "pharmacies_count",
                                                              "pharmacies_per_10k", "population")} for s in nb if s],
              "nearby": e.loc.nearby(lat, lon) if point else None, "map": e.loc.map_payload(did, point),
              "assess": e.loc.assess(st)})


@app.get("/api/map/points")
def map_points(bbox: str, layers: str = "pharmacies,health", limit: int = 3000):
    try:
        b = [float(x) for x in bbox.split(",")]
        assert len(b) == 4
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "bbox = minLon,minLat,maxLon,maxLat")
    return J(engine().loc.points_in_bbox(b, set(layers.split(",")), min(limit, 5000)))


@app.post("/api/nearby")
def near_me(body: NearIn):
    """Nuqta atrofidagi dorixonalar. Koordinata so'rov tanasida keladi (URL'da emas — kirish logiga tushmaydi),
    hech qayerga saqlanmaydi va AI'ga yuborilmaydi: bu oddiy baza qidiruvi."""
    res = engine().loc.near_me(body.lat, body.lon, body.radius)
    res["outside"] = res["district"] is None
    out = J(res)
    out.headers["Cache-Control"] = "no-store"
    return out


@app.get("/api/map/districts")
def map_districts(region: str | None = None):
    """Viloyat (yoki butun mamlakat) tumanlari — zichlik bo'yicha bo'yash uchun."""
    d = engine().store.df("districts")
    if region:
        d = d[d.region == region]
    feats = []
    for r in d.itertuples():
        if not isinstance(r.geojson, str):
            continue
        feats.append({"type": "Feature", "geometry": json.loads(r.geojson),
                      "properties": {"district_id": r.district_id, "name": r.district, "region": r.region,
                                     "per_10k": r.pharmacies_per_10k, "region_per_10k": r.region_per_10k,
                                     "pharmacies_count": int(r.pharmacies_count)}})
    return J({"type": "FeatureCollection", "features": feats})


# ------------------------------------------------------------------ xarajat kalkulyatori

@app.get("/api/cost/groups")
def cost_groups(lang: str = "uz"):
    e = engine()
    cat = cost_mod.groups_catalog(lang)
    prices = cost_mod.group_prices(e.drugs.df, [g["id"] for g in cat], lang)
    for g in cat:
        items = [p for p in prices if p["group"] == g["id"]]
        g["items"] = [{"mnn": p["mnn"], "packages": p["packages"], "median_wholesale_uzs": p["median_wholesale_uzs"]}
                      for p in items]
    return J({"groups": cat, "official": {k: v for k, v in e.official().items() if not k.endswith("_src")}})


def _cost_result(body: CostIn) -> dict:
    return engine().cost_result(body.model_dump(), body.lang)


@app.post("/api/cost/calc")
def cost_calc(body: CostIn):
    if body.device_id and credits.valid_id(body.device_id) and body.charge:
        if not credits.allowed(body.device_id, "cost_report"):
            return J({"error": "tariff", "needed_tariff": "novda"}, 402)
        acc = credits.charge(body.device_id, settings.credit_costs["cost_report"])
        if not acc["ok"]:
            return J({"error": "no_credits", "needed": settings.credit_costs["cost_report"], "balance": acc["balance"]}, 402)
    res = _cost_result(body)
    if body.device_id and credits.valid_id(body.device_id):
        res["credits"] = credits.get(body.device_id)
    return J(res)


@app.post("/api/cost/pdf")
def cost_pdf(body: CostIn):
    if body.device_id and credits.valid_id(body.device_id) and body.charge:
        if not credits.allowed(body.device_id, "pdf"):
            return J({"error": "tariff", "needed_tariff": "novda"}, 402)
        acc = credits.charge(body.device_id, settings.credit_costs["pdf"])
        if not acc["ok"]:
            return J({"error": "no_credits", "needed": settings.credit_costs["pdf"], "balance": acc["balance"]}, 402)
    res = clean(_cost_result(body))
    pdf = render_pdf(res, body.lang)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="novda-xarajat-hisobi.pdf"'})


# ------------------------------------------------------------------ dorixona pasporti (biznes reja)

@app.get("/api/license/checklist")
def license_checklist(lang: str = "uz"):
    """Litsenziya talablari ro'yxati — lex.uz indeksidagi 29-ilova matnidan (5- va 9-bandlar)."""
    return J(license_mod.checklist(engine().store.df("law_chunks"), lang))


class PassportIn(BaseModel):
    device_id: str | None = None
    lang: str = "uz"
    passport: dict[str, Any] = Field(default_factory=dict)
    charge: bool = True
    # OneID'dagi ism — faqat PDF muqovasiga yoziladi: saqlanmaydi, logga yozilmaydi, AI'ga yuborilmaydi
    owner_name: str | None = Field(default=None, max_length=160)


def _num_or_none(v):
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _pdf_map_info(e, loc: dict, inputs: dict) -> dict:
    """PDF'dagi mini xarita uchun: nuqta + atrofdagi dorixona/shifoxonalar yoki (nuqta bo'lmasa) tuman chegarasi."""
    lat, lon = _num_or_none(loc.get("lat")), _num_or_none(loc.get("lon"))
    if lat is not None and lon is not None:
        d_lat, d_lon = 0.022, 0.03  # ~2,4 km x 2,6 km — xarita maydonidan biroz keng
        pts = e.loc.points_in_bbox([lon - d_lon, lat - d_lat, lon + d_lon, lat + d_lat], {"pharmacies", "health"}, 2500)
        # sanoq (8 / 21) bilan mos bo'lsin: faqat aniq geokodlangan (uy, ko'cha) dorixonalar
        ph = [x for x in pts.get("pharmacies", []) if x.get("precision") in ("uy", "ko'cha")]
        return {"point": (lat, lon), "pharmacies": ph, "health": pts.get("health", [])}
    did = inputs.get("district_id")
    if did:
        d = e.store.df("districts")
        row = d[d.district_id == did]
        if len(row) and isinstance(row.iloc[0].geojson, str):
            geom = json.loads(row.iloc[0].geojson)
            xs, ys = [], []
            rings = geom["coordinates"] if geom.get("type") == "Polygon" else [p_[0] for p_ in geom.get("coordinates", [])]
            for r in rings[:1] if geom.get("type") == "Polygon" else rings:
                for c in r:
                    xs.append(c[0])
                    ys.append(c[1])
            if xs:
                pts = e.loc.points_in_bbox([min(xs), min(ys), max(xs), max(ys)], {"pharmacies"}, 3000)
                ph = [x for x in pts.get("pharmacies", []) if x.get("precision") in ("uy", "ko'cha")]
                return {"polygon": geom, "pharmacies": ph}
    return {}


@app.post("/api/passport/pdf")
def passport_pdf(body: PassportIn):
    """"Mening dorixonam" paneli -> PDF biznes reja (joy, bino, litsenziya ro'yxati, xarajat, assortiment)."""
    if body.device_id and credits.valid_id(body.device_id) and body.charge:
        if not credits.allowed(body.device_id, "pdf"):
            return J({"error": "tariff", "needed_tariff": "novda"}, 402)
        acc = credits.charge(body.device_id, settings.credit_costs["pdf"])
        if not acc["ok"]:
            return J({"error": "no_credits", "needed": settings.credit_costs["pdf"], "balance": acc["balance"]}, 402)
    e = engine()
    p = body.passport or {}
    loc = p.get("location") or {}
    b = p.get("building") or {}
    assort = (p.get("assortment") or {}).get("groups") or []
    inputs = dict(((p.get("cost") or {}).get("inputs")) or {})
    # pasportdagi eng so'nggi qiymatlar ustun (foydalanuvchi panelda o'zgartirgan bo'lishi mumkin)
    staff = p.get("staff") if isinstance(p.get("staff"), dict) else {"staff_count": p.get("staff")}
    for k, v in (("district_id", loc.get("district_id")), ("lat", _num_or_none(loc.get("lat"))),
                 ("lon", _num_or_none(loc.get("lon"))), ("building", b.get("type")),
                 ("area_m2", _num_or_none(b.get("area_m2"))), ("rent_month", _num_or_none(b.get("rent_month"))),
                 ("buy_price", _num_or_none(b.get("buy_price"))), ("staff_count", _num_or_none(staff.get("staff_count"))),
                 ("salary", _num_or_none(staff.get("salary"))),
                 ("hours", staff.get("hours") if staff.get("hours") in ("normal", "24/7") else None)):
        if v is not None:
            inputs[k] = v
    if assort:
        inputs["groups"] = [g for g in assort if g in cost_mod.GROUPS]
    allowed = set(CostIn.model_fields) - {"device_id", "lang", "charge"}
    inputs = {k: v for k, v in inputs.items() if k in allowed}
    res = clean(e.cost_result(inputs, body.lang))
    chk = license_mod.checklist(e.store.df("law_chunks"), body.lang)
    done = set(((p.get("license") or {}).get("checked")) or [])
    names = {g["id"]: g["name"] for g in cost_mod.groups_catalog(body.lang)}
    plan = {
        "label": loc.get("label") or None,
        "building": b, "staff": _num_or_none(staff.get("staff_count")), "budget": _num_or_none(p.get("budget")),
        "checklist": [{"article": it["article"], "title": it["title"], "critical": it["critical"], "done": it["id"] in done}
                      for it in chk["items"]],
        "license_doc": {"title": chk.get("doc_title"), "url": chk.get("url")},
        "groups": [names.get(g, g) for g in assort],
        "notes": (p.get("notes") or None) if isinstance(p.get("notes"), str) else None,
    }
    # hujjat raqami + QR (pasportning biznes qismi saqlanadi, ism — yo'q), to'ldirilgan bo'limlar, mini xarita
    doc = passport_docs.issue(p, body.lang)
    owner = " ".join((body.owner_name or "").split())[:120] or None
    plan.update(owner=owner, doc_no=doc["doc_no"], date=doc["date"], qr_url=doc["url"],
                filled=passport_docs.filled_sections(p, len(chk["items"])), map=_pdf_map_info(e, loc, inputs))
    pdf = render_pdf(res, body.lang, plan=plan)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="novda-dorixona-pasporti.pdf"'})


@app.get("/api/passport/doc/{doc_no}")
def passport_doc(doc_no: str, k: str | None = None):
    """PDF'dagi QR kod: hujjat raqami + kalit bo'yicha pasport nusxasi (shaxsiy ma'lumotsiz)."""
    rec = passport_docs.get(doc_no, k)
    if rec is None:
        return J({"error": "not_found"}, 404)
    return J(rec)


# ------------------------------------------------------------------ kirish: OneID (yoki demo)

@app.get("/api/auth/status")
def auth_status():
    return J(oneid.status())


@app.get("/api/auth/oneid/start")
def auth_start(app_redirect: str | None = None):
    """OneID sahifasiga havola. Kalitlar yo'q bo'lsa {"mode": "demo"} — ilova demo kirishni ko'rsatadi."""
    return J(oneid.start(app_redirect))


@app.get("/api/auth/oneid/callback")
async def auth_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    """OneID shu manzilga qaytaradi (ONEID_REDIRECT_URI). Ilovaga faqat bir martalik chipta yuboriladi."""
    target, q = await oneid.callback(code, state, error)
    if not target:
        return J({"error": "state", "message": "Kirish seansi eskirgan. Ilovada qaytadan kiring."}, 400)
    sep = "&" if "?" in target else "?"
    return RedirectResponse(target + sep + q, status_code=302)


@app.post("/api/auth/demo")
def auth_demo():
    """Demo OneID: to'qima test foydalanuvchi (haqiqiy shaxs emas)."""
    if oneid.status()["configured"]:
        return J({"error": "demo_disabled"}, 403)
    return J({"ticket": oneid.demo_ticket()})


class TicketIn(BaseModel):
    ticket: str = Field(min_length=10, max_length=100)


@app.post("/api/auth/redeem")
def auth_redeem(body: TicketIn):
    """Bir martalik chipta -> foydalanuvchi ma'lumoti (serverdan shu zahoti o'chadi)."""
    user = oneid.redeem(body.ticket)
    if not user:
        return J({"error": "ticket", "message": "Chipta eskirgan yoki ishlatilgan."}, 404)
    return J({"user": user})


@app.post("/api/auth/logout")
def auth_logout():
    """Serverda shaxsiy ma'lumot saqlanmaydi — ilova o'z qurilmasidagi hamma narsani o'chiradi."""
    return J({"ok": True})


# ------------------------------------------------------------------ ovoz

@app.get("/api/voice/status")
def voice_status():
    return J(get_provider().status().__dict__)


@app.post("/api/voice/stt")
async def voice_stt(request: Request, lang: str = "uz"):
    audio = await request.body()
    if not audio or len(audio) > 10 * 1024 * 1024:
        raise HTTPException(400, "audio bo'sh yoki juda katta")
    try:
        text = await get_provider().stt(audio, request.headers.get("content-type", "audio/m4a"), lang)
    except VoiceUnavailable as e:
        return J({"error": "voice_unavailable", "reason": str(e)}, 503)
    return J({"text": text})


class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    lang: str = "uz"


@app.post("/api/voice/tts")
async def voice_tts(body: TtsIn):
    try:
        audio, mime = await get_provider().tts(body.text, body.lang)
    except VoiceUnavailable as e:
        return J({"error": "voice_unavailable", "reason": str(e)}, 503)
    return Response(audio, media_type=mime)


# Xarita sahifalari keshlanmaydi (kalit o'zgarsa darhol yangisi ochiladi); Referer Yandex kalit tekshiruvi uchun kerak
_MAP_HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "strict-origin-when-cross-origin"}


@app.get("/map")
def map_page(engine: str | None = None, reason: str | None = None):
    """Xarita sahifasi (web'da iframe, telefonda WebView ichida).

    Tartib: Yandex 3.0 (3D) -> ochilmasa Yandex 2.1 (engine=y21) -> u ham ochilmasa Leaflet (engine=leaflet).
    Har safar avval 3.0 sinaladi, shuning uchun kalit 3.0 da ochilganda 3D o'zi yoqiladi.
    """
    st = maps_mod.status()
    if engine == "y21" and st["engine"] == "yandex":
        return HTMLResponse(maps_mod.yandex21_page(), headers=_MAP_HEADERS)
    if engine not in ("leaflet", "y21") and st["engine"] == "yandex":
        return HTMLResponse(maps_mod.yandex_page(), headers=_MAP_HEADERS)
    return HTMLResponse(maps_mod.leaflet_page(reason or st["reason"]), headers=_MAP_HEADERS)


@app.get("/pano")
def pano_page():
    """Yandex ko'cha panoramasi (JS API 2.1) — alohida sahifa, xarita (3.0) bilan aralashmaydi."""
    return HTMLResponse(maps_mod.pano_page(), headers=_MAP_HEADERS)


@app.get("/api/map/config")
def map_config():
    """Ilova uchun: qaysi xarita ishlaydi va panorama bormi. Kalit qaytarilmaydi."""
    return J({**maps_mod.status(), "lang": maps_mod.lang()})


@app.get("/")
def root():
    return J({"name": "Novda AI API", "docs": "/docs", "health": "/api/health"})
