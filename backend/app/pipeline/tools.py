"""Claude uchun vositalar (tool use / function calling).

Har bir vosita bazadan faktlar qaytaradi (Claude shu faktlardan yozadi) va ilovaga kartochka beradi
(narx jadvali, qonun moddalari, joy + xarita, xarajat hisobi). Rasmiy fakt faqat shu yerdan keladi.

Vositalar:
  search_drug_prices   — referent narxlar ro'yxatidan dori narxi
  get_drug_analogs     — bir xil MNN'li analoglar
  search_law           — lex.uz hujjatlari (modda/band matni bilan)
  get_district_stats   — tuman/shahar ko'rsatkichlari (yoki viloyat bo'yicha tumanlar ro'yxati)
  geocode_place        — joy nomidan koordinata (OSM joylari, keyin Nominatim)
  find_nearby          — nuqta atrofida 500 m / 1 km: dorixona, shifoxona, klinika
  cost_calculator      — ochilish xarajatlari (rasmiy to'lovlar + foydalanuvchi kiritgan raqamlar)
  save_to_passport     — foydalanuvchining o'z qarorlari ("Dorixona pasporti" paneli uchun)
"""
from __future__ import annotations

import copy
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

from app.config import settings
from app.jsonutil import clean
from app.pipeline.evidence import Evidence, Fact, build_law, build_price, fmt_money, fmt_num, region_label, tr
from app.services import cost as cost_mod
from app.services import credits
from app.textnorm import translit_key

log = logging.getLogger("novda.tools")

GROUP_IDS = list(cost_mod.GROUPS)


def _n(t: str, **kw) -> dict:
    """Ixtiyoriy (null bo'lishi mumkin) maydon."""
    return {"type": [t, "null"], **kw}


def _ne(values: list[str], **kw) -> dict:
    """Ixtiyoriy enum maydon (strict rejimda enum + null faqat anyOf orqali)."""
    return {"anyOf": [{"type": "string", "enum": values}, {"type": "null"}], **kw}


TOOLS: list[dict] = [
    {
        "name": "search_drug_prices",
        "description": (
            "Search the official referent price list of medicines (referent-prices.xlsx, 12 732 rows) by trade name, "
            "INN/MNN (Latin, Cyrillic or Uzbek spelling; typos are tolerated) or registration number (DV/X ...). "
            "Returns packages with ceiling, wholesale and retail prices, manufacturer and registration number, and a "
            "price table card for the user. Use it for every question about a medicine's price, whether it is in the "
            "list, its manufacturer or registration. Returns NOT_FOUND when the medicine is not in the list."),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Medicine name as the user wrote it, or MNN, or registration number."},
                "include_analogs": {"type": "boolean", "description": "Also return analogs with the same MNN."},
            },
            "required": ["query", "include_analogs"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "get_drug_analogs",
        "description": (
            "Find analogs of a medicine — other trade names with the same INN/MNN in the referent price list, with "
            "retail prices. Use when the user asks for cheaper alternatives, substitutes or analogs."),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Trade name or MNN."}},
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "search_law",
        "description": (
            "Search the legal database: 13 lex.uz documents split into articles/bands, in Uzbek and Russian. "
            "Covers pharmacy licensing (Unified licensing regulation VMQ-80, annex 29: documents, fees, review period, "
            "license requirements for premises, staff, video recording, cash registers, validity), the Law on medicines "
            "and pharmaceutical activity, the Licensing law, the State duty law, drug registration and certification, "
            "referent price registration, drug-related articles of the Customs, Tax and Administrative codes, and "
            "presidential decrees including the BHM (base calculation amount). Returns exact article texts with "
            "document title, number, date and lex.uz link, and a law card for the user."),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query with the key legal terms, in the user's language."},
                "detailed": {"type": "boolean", "description": "true only when the user asks for a detailed analysis (more articles)."},
            },
            "required": ["query", "detailed"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "get_district_stats",
        "description": (
            "Statistics for a district or city (tuman/shahar) of Uzbekistan: number of pharmacies (official registry "
            "Ozbekiston_dorixonalari.xlsx), population (siat.stat.uz), pharmacies per 10 000 residents compared with "
            "the region average, residents per pharmacy, hospitals, polyclinics, doctors, average wage, and the nearest "
            "neighbouring districts. Shows a card with a map of the district and its neighbours. If `place` is a region "
            "(viloyat) name, returns the list of its districts with their density instead. Prefer district_id when it "
            "is known from the profile or an earlier result."),
        "input_schema": {
            "type": "object",
            "properties": {
                "place": _n("string", description="District, city or region name as the user wrote it, e.g. 'Urgut', 'Samarqand shahri', 'Chilonzor', 'Samarqand viloyati'."),
                "district_id": _n("string", description="Exact district id, e.g. 'urgut|tuman|Samarqand'."),
            },
            "required": ["place", "district_id"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "geocode_place",
        "description": (
            "Find the coordinates of a named place in Uzbekistan — a landmark, street, mahalla, village, bazaar, "
            "hospital or address — using the local OpenStreetMap place index, then Nominatim. Use it before "
            "find_nearby when the user describes a location in words. Returns up to 3 candidates with their district."),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Place name or address as the user wrote it."},
                "district_id": _n("string", description="District id to search in, when known."),
            },
            "required": ["query", "district_id"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "find_nearby",
        "description": (
            "Competition and demand around an exact point: number of pharmacies with a house/street-precise address, "
            "hospitals and clinics within 500 m and 1 km, the nearest ones with distances, plus the statistics of the "
            "district that contains the point. Shows a map with 500 m and 1 km circles, the district and its "
            "neighbours."),
        "input_schema": {
            "type": "object",
            "properties": {
                "lat": {"type": "number", "description": "Latitude."},
                "lon": {"type": "number", "description": "Longitude."},
                "label": _n("string", description="Short name of the place, e.g. 'Registon yonida'."),
            },
            "required": ["lat", "lon", "label"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "cost_calculator",
        "description": (
            "Estimate the cost of opening a pharmacy. Official lines come from the database: license application fee "
            "and state duty (VMQ-80 annex 29 bands 6 and 7, multiples of the BHM), minimum premises area, starting "
            "stock at official median wholesale prices times the quantity. Every other line (rent, purchase, "
            "renovation, equipment, salaries, utilities) comes ONLY from numbers the user gave — omit a field when the "
            "user has not said it; never invent or estimate them. Returns one-time and monthly totals, each line "
            "tagged official / user / mixed, the list of missing inputs, and a cost card. All money in so'm."),
        "input_schema": {
            "type": "object",
            "properties": {
                "district_id": {"type": "string"},
                "place": {"type": "string", "description": "District or city name if district_id is unknown."},
                "lat": {"type": "number"},
                "lon": {"type": "number"},
                "building": {"type": "string", "enum": ["own", "rent", "buy"]},
                "rent_month": {"type": "number", "description": "Monthly rent, as the user said."},
                "buy_price": {"type": "number", "description": "Purchase price."},
                "area_m2": {"type": "number"},
                "renovation": {"type": "number"},
                "equipment": {"type": "number"},
                "staff_count": {"type": "number"},
                "salary": {"type": "number", "description": "Monthly salary per employee."},
                "groups": {"type": "array", "items": {"type": "string", "enum": GROUP_IDS},
                           "description": "Starting assortment groups."},
                "qty_per_item": {"type": "number", "description": "Packages of each medicine for the starting stock."},
                "utilities": {"type": "number", "description": "Monthly utilities."},
                "hours": {"type": "string", "enum": ["normal", "24/7"]},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "save_to_passport",
        "description": (
            "Save the user's own decisions and facts about THEIR pharmacy into the 'Dorixona pasporti' (pharmacy plan) "
            "panel that the app shows next to the chat: chosen place, building type, area, rent or purchase price, "
            "budget, staff, salary, assortment groups, working hours, notes. Call it whenever the user tells you such "
            "a detail; include only the fields the user mentioned. Never put official facts or your own guesses here."),
        "input_schema": {
            "type": "object",
            "properties": {
                "place_text": {"type": "string", "description": "Address or place in the user's words."},
                "district_id": {"type": "string"},
                "lat": {"type": "number"},
                "lon": {"type": "number"},
                "building": {"type": "string", "enum": ["own", "rent", "buy"]},
                "area_m2": {"type": "number"},
                "rent_month": {"type": "number"},
                "buy_price": {"type": "number"},
                "budget": {"type": "number"},
                "staff_count": {"type": "number"},
                "salary": {"type": "number"},
                "groups": {"type": "array", "items": {"type": "string", "enum": GROUP_IDS}},
                "hours": {"type": "string", "enum": ["normal", "24/7"]},
                "notes": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
]

TOOL_NAMES = {t["name"] for t in TOOLS}

STATUS = {  # ilovada "nima qilyapti" yozuvi uchun
    "search_drug_prices": "prices", "get_drug_analogs": "prices", "search_law": "laws",
    "get_district_stats": "place", "geocode_place": "place", "find_nearby": "place",
    "cost_calculator": "cost", "save_to_passport": "passport",
}


# ------------------------------------------------------------------ holat


# geocode_place: joy turi va ma'muriy so'zlar (mahalliy aholi punktlari ro'yxatida qidirishdan oldin olib tashlanadi)
_GEO_GENERIC = {translit_key(w) for w in (
    "shahri", "shahar", "shahrida", "tumani", "tuman", "tumanida", "viloyati", "viloyat", "viloyatida", "markazi", "markazida",
    "maydoni", "maydon", "ko'chasi", "ko'cha", "xiyoboni", "xiyobon", "shoh", "bozori", "bozor", "mahallasi", "mahalla", "mfy",
    "город", "района", "район", "область", "улица", "улицы", "площадь", "рынок", "рынка", "махалля", "проспект", "центр")}
_GEO_LANDMARK = re.compile(
    r"(ko.chas|xiyobon|prospekt|maydon|bozor|park\b|bog.i\b|kasalxona|shifoxona|poliklinika|mehmonxona|metro|bekat|universitet|"
    r"maktab|masjid|savdo\s*markaz|улиц|проспект|площад|рынок|рынк|парк|больниц|поликлиник|гостиниц|метро|остановк|университет|"
    r"школ|мечет|торгов)", re.I)


@dataclass
class TurnState:
    """Bitta savol-javob davomidagi umumiy holat (faktlar, manbalar, kartochkalar)."""
    lang: str = "uz"
    region: str | None = None
    district_id: str | None = None
    device_id: str | None = None
    facts: list[Fact] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    templates: list[str] = field(default_factory=list)
    card_keys: set = field(default_factory=set)
    tools_used: list[str] = field(default_factory=list)
    charged: int = 0


@dataclass
class ToolOutput:
    content: str
    is_error: bool = False
    facts: list[Fact] = field(default_factory=list)
    cards: list[dict] = field(default_factory=list)
    patch: dict | None = None
    texts: list[str] = field(default_factory=list)  # grounding uchun qo'shimcha matn (masalan, NOT_FOUND)
    sources_changed: bool = False


class ToolInputError(ValueError):
    pass


# ------------------------------------------------------------------ yordamchilar


def _remap(obj, sid_map: dict):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "source_id" and isinstance(v, str):
                out[k] = sid_map.get(v, v)
            elif k == "source_ids" and isinstance(v, list):
                out[k] = [sid_map.get(x, x) for x in v]
            else:
                out[k] = _remap(v, sid_map)
        return out
    if isinstance(obj, list):
        return [_remap(x, sid_map) for x in obj]
    return obj


def _num(v, lo: float | None = None, hi: float | None = None) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, str):
        v = re.sub(r"[\s ']", "", v).replace(",", ".")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ToolInputError(f"not a number: {v!r}")
    if (lo is not None and f < lo) or (hi is not None and f > hi):
        raise ToolInputError(f"out of range: {f}")
    return f


def _str(v, max_len: int = 300) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise ToolInputError("expected a string")
    v = v.strip()
    return v[:max_len] or None


def _enum(v, allowed: set):
    if v is None:
        return None
    if v not in allowed:
        raise ToolInputError(f"unexpected value {v!r}")
    return v


def _groups(v) -> list[str] | None:
    if v is None:
        return None
    if not isinstance(v, list):
        raise ToolInputError("groups must be a list")
    return [g for g in v if g in GROUP_IDS]


def _fact_lines(facts: list[Fact], sources: list[dict]) -> str:
    title = {s["id"]: s.get("title") for s in sources}
    return "\n".join(f"[{f.id}] {f.text} (source {f.source_id}: {title.get(f.source_id, '')})" for f in facts)


_nominatim_lock = threading.Lock()
_nominatim_last = [0.0]


# ------------------------------------------------------------------ vositalar


def _cost_line(r: dict) -> dict:
    """Pasport paneli uchun xarajat qatori: summa, belgi (rasmiy / siz kiritgan / taxmin) va qisqa manba."""
    src = r.get("source")
    first = (src[0] if isinstance(src, list) and src else src) if src else None
    title = None
    if isinstance(first, dict):
        title = " ".join(x for x in (first.get("title"), first.get("article") or first.get("detail")) if x)[:120] or None
    return {"key": r.get("key"), "label": r["label"], "amount": r["amount"], "tag": r["tag"],
            "tag_label": r.get("tag_label"), "src": title}


class ToolBox:
    def __init__(self, engine):
        self.e = engine
        self._places = None

    # -------------------------------------------------- umumiy
    def run(self, name: str, args: dict, turn: TurnState) -> ToolOutput:
        if name not in TOOL_NAMES:
            return ToolOutput(f"Unknown tool {name!r}. Available: {', '.join(sorted(TOOL_NAMES))}.", is_error=True)
        if not isinstance(args, dict):
            return ToolOutput("Tool input must be a JSON object.", is_error=True)
        turn.tools_used.append(name)
        try:
            return getattr(self, "t_" + name)(args, turn)
        except ToolInputError as e:
            return ToolOutput(f"Invalid input: {e}. Check the parameters and call again.", is_error=True)
        except Exception as e:  # noqa: BLE001 — vosita xatosi suhbatni buzmasin
            log.warning("vosita xatosi %s: %s", name, type(e).__name__)
            return ToolOutput("Tool failed internally. Tell the user this data is temporarily unavailable.", is_error=True)

    def _merge(self, ev: Evidence, turn: TurnState, header: str = "FACTS") -> ToolOutput:
        """Evidence'dagi manba va fakt raqamlarini butun javob bo'yicha yagona qilib qayta raqamlaydi."""
        sid_map = {}
        for s in ev.sources:
            ex = next((x for x in turn.sources if x.get("key") == s.get("key")), None)
            if ex:
                sid_map[s["id"]] = ex["id"]
            else:
                nid = f"S{len(turn.sources) + 1}"
                turn.sources.append({**s, "id": nid})
                sid_map[s["id"]] = nid
        new_facts = []
        for f in ev.facts:
            nf = Fact(f"F{len(turn.facts) + 1}", f.text, sid_map.get(f.source_id, f.source_id), list(f.numbers),
                      list(f.labels), list(f.names))
            turn.facts.append(nf)
            new_facts.append(nf)
        cards = []
        for c in ev.cards:
            c = _remap(c, sid_map)
            key = self._card_key(c)
            if key in turn.card_keys:
                continue
            turn.card_keys.add(key)
            cards.append(clean(c))
        if ev.template:
            turn.templates.append(ev.template)
        content = f"{header} (official database; use only these numbers, names and article labels):\n" + \
            _fact_lines(new_facts, turn.sources) + "\nThe user already sees a card with the details under your answer."
        return ToolOutput(content, facts=new_facts, cards=cards, sources_changed=bool(ev.sources))

    @staticmethod
    def _card_key(c: dict) -> str:
        t = c.get("type")
        if t == "price":
            return f"price:{c.get('match', {}).get('name')}:{len(c.get('analogs') or [])}"
        if t == "law":
            return "law:" + ",".join(f"{i.get('doc_key')}/{i.get('article')}" for i in c.get("items", []))
        if t == "location":
            m = (c.get("map") or {}).get("marker")
            return f"location:{c.get('stats', {}).get('district_id')}:{m}"
        if t == "cost":
            return "cost:" + json.dumps((c.get("result") or {}).get("totals"), sort_keys=True)
        return f"{t}:{json.dumps(c, sort_keys=True, default=str)[:200]}"

    def _not_found(self, ev: Evidence, extra: str = "") -> ToolOutput:
        text = ev.template or tr(ev.lang, "no_data")
        cards = [clean(c) for c in ev.cards]
        return ToolOutput(
            "NOT_FOUND. " + text + ("\n" + extra if extra else "") +
            "\nTell the user plainly that this is not in our database (\"Bu ma'lumot bazamizda yo'q\" / "
            "\"Этих данных нет в нашей базе\") and where to check officially. Do not guess.",
            cards=cards, texts=[text])

    def _charge(self, turn: TurnState, kind: str, extra_only: bool = False) -> str | None:
        """Kredit yechish. Xato bo'lsa — Claude uchun izoh matni, aks holda None."""
        dev = turn.device_id
        if not dev or not credits.valid_id(dev):
            return None
        if not credits.allowed(dev, kind):
            return ("TARIFF_REQUIRED: this feature needs the «Novda» tariff. Tell the user they can enable it in "
                    "Profile → Tariffs (a demo activation is available).")
        amount = settings.credit_costs.get(kind, 1) - (settings.credit_costs["simple"] if extra_only else 0)
        if amount <= 0:
            return None
        acc = credits.charge(dev, amount)
        if not acc["ok"]:
            return f"NO_CREDITS: not enough credits (needed {amount}, balance {acc['balance']}). Tell the user to top up."
        turn.charged += amount
        return None

    # -------------------------------------------------- dori narxlari
    def _price(self, query: str, analogs: bool, turn: TurnState) -> ToolOutput:
        drugs = self.e.drugs
        matches = drugs.find(query)
        if not matches:
            matches = drugs.find_manufacturer(query)
        ev = Evidence("price", turn.lang)
        build_price(ev, matches, drugs, {"analogs"} if analogs else set(), asked=None if matches else query)
        if not matches:
            return self._not_found(ev, (
                "Official source: the Ministry of Health referent price list. Do not tell the user the active "
                "substance, composition or analogs of this name from memory; if the user knows the active substance "
                "(MNN), offer to search by it."))
        out = self._merge(ev, turn)
        card = next((c for c in out.cards if c.get("type") == "price"), None)
        if card and card.get("rows"):
            best = min((r for r in card["rows"] if r.get("retail_uzs") is not None), key=lambda r: r["retail_uzs"], default=None)
            out.patch = {"drugs_seen": [{"name": card["match"]["name"], "total": card["total"],
                                         "min_retail": best["retail_uzs"] if best else None,
                                         "source_id": card.get("source_id")}]}
        return out

    def t_search_drug_prices(self, a: dict, turn: TurnState) -> ToolOutput:
        q = _str(a.get("query"), 120)
        if not q:
            raise ToolInputError("query is empty")
        return self._price(q, bool(a.get("include_analogs")), turn)

    def t_get_drug_analogs(self, a: dict, turn: TurnState) -> ToolOutput:
        q = _str(a.get("query"), 120)
        if not q:
            raise ToolInputError("query is empty")
        return self._price(q, True, turn)

    # -------------------------------------------------- qonunlar
    def t_search_law(self, a: dict, turn: TurnState) -> ToolOutput:
        q = _str(a.get("query"), 300)
        if not q:
            raise ToolInputError("query is empty")
        deep = bool(a.get("detailed"))
        note = ""
        if deep:
            err = self._charge(turn, "law_deep", extra_only=True)
            if err:
                deep, note = False, "Detailed mode is not available on this tariff; showing the short answer. "
        hits = self.e.laws.search(q, lang=turn.lang, k=5 if deep else 3)
        hits = [h for h in hits if h.score >= 8.0]
        ev = Evidence("law", turn.lang)
        build_law(ev, hits, self.e.store.frames.get("law_docs"), deep)
        if not hits:
            return self._not_found(ev, "Official source: lex.uz.")
        out = self._merge(ev, turn)
        if note:
            out.content = note + out.content
        law = next((c for c in out.cards if c.get("type") == "law"), None)
        if law:
            out.patch = {"laws_seen": [{"doc_key": i["doc_key"], "article": i["article"], "doc_title": i["doc_title"]}
                                       for i in law["items"]]}
        return out

    # -------------------------------------------------- joy
    def _resolve_district(self, place: str | None, district_id: str | None, turn: TurnState):
        loc = self.e.loc
        if district_id and loc.district_row(district_id) is not None:
            return district_id, False, None
        if place:
            refs = loc.find_districts(place, region_hint=turn.region)
            region = loc.find_region(place)
            if refs and not (region and re.search(r"viloyat|oblast|област|respublika", place, re.I)):
                return refs[0].district_id, refs[0].ambiguous, None
            if region:
                return None, False, region
            key = translit_key(place)
            for reg in loc.regions:
                if translit_key(reg) == key:
                    return None, False, reg
            if refs:
                return refs[0].district_id, refs[0].ambiguous, None
        return None, False, None

    def _location_patch(self, card: dict, label: str | None = None) -> dict:
        st = card.get("stats") or {}
        marker = (card.get("map") or {}).get("marker")
        p = {"district_id": st.get("district_id"), "district": st.get("district"), "region": st.get("region"),
             "kind": st.get("kind"), "pharmacies_count": st.get("pharmacies_count"), "population": st.get("population"),
             "per_10k": st.get("pharmacies_per_10k"), "region_per_10k": st.get("region_per_10k"),
             "density_level": (card.get("assess") or {}).get("density_level"),
             "source_ids": card.get("source_ids")}
        if marker:
            p["lat"], p["lon"] = marker[0], marker[1]
            nb = card.get("nearby") or {}
            p["nearby"] = {"pharmacies_500": (nb.get("pharmacies") or {}).get("500"),
                           "pharmacies_1000": (nb.get("pharmacies") or {}).get("1000")}
        if label:
            p["label"] = label
        return {"location": p}

    def t_get_district_stats(self, a: dict, turn: TurnState) -> ToolOutput:
        place = _str(a.get("place"), 120)
        did = _str(a.get("district_id"), 120)
        did, amb, region = self._resolve_district(place, did, turn)
        if region and not did:
            return self._region_overview(region, turn)
        if not did:
            ev = Evidence("location", turn.lang)
            ev.template = tr(turn.lang, "no_data")
            return ToolOutput(
                f"NOT_FOUND: no district or city named {place!r} in the database. Ask the user to clarify the "
                "district or city name (it may be misspelled), or offer a list of districts of their region.",
                texts=[place or ""])
        ev = Evidence("location", turn.lang)
        self.e.location_evidence(ev, did, None, amb)
        if not ev.facts:
            return self._not_found(ev)
        out = self._merge(ev, turn)
        if amb:
            out.content += "\nNOTE: the name is ambiguous (city vs district). Mention which one you used and offer the other."
        card = next((c for c in out.cards if c.get("type") == "location"), None)
        if card:
            out.patch = self._location_patch(card)
        return out

    def _region_overview(self, region: str, turn: TurnState) -> ToolOutput:
        d = self.e.store.df("districts")
        d = d[d.region == region].sort_values("pharmacies_per_10k")
        if not len(d):
            return ToolOutput(f"NOT_FOUND: region {region!r} has no districts in the database.")
        ru = turn.lang == "ru"
        ev = Evidence("location", turn.lang)
        sid = ev.add_source({"key": "excel:pharmacies", "type": "excel", "title": "Ozbekiston_dorixonalari.xlsx",
                             "detail": region_label(region, turn.lang), "updated": self.e.updated().get("pharmacies")})
        r0 = d.iloc[0]
        rph, rper = r0.region_pharmacies, r0.region_per_10k
        label = region_label(region, turn.lang)
        if ru:
            ev.add_fact(f"{label}: районов и городов в базе — {len(d)}, аптек — {fmt_num(rph)}, "
                        f"в среднем {fmt_num(rper)} аптек на 10 тысяч жителей.", sid, [len(d), rph, rper, 10000])
        else:
            ev.add_fact(f"{label}: bazada {len(d)} ta tuman va shahar, dorixonalar {fmt_num(rph)} ta, "
                        f"o'rtacha 10 ming aholiga {fmt_num(rper)} ta.", sid, [len(d), rph, rper, 10000])
        items = [f"{r.district} — {int(r.pharmacies_count)} ({fmt_num(r.pharmacies_per_10k)})" for r in d.itertuples()]
        ev.add_fact(("Районы (аптек; на 10 тыс. жителей): " if ru else "Tumanlar (dorixonalar soni; 10 ming aholiga): ")
                    + "; ".join(items) + ".", sid,
                    [x for r in d.itertuples() for x in (r.pharmacies_count, r.pharmacies_per_10k or 0)] + [10000],
                    names=list(d.district))
        ev.cards.append({"type": "region", "region": region, "region_per_10k": rper, "region_pharmacies": rph,
                         "districts": [{"district_id": r.district_id, "district": r.district,
                                        "pharmacies_count": int(r.pharmacies_count), "per_10k": r.pharmacies_per_10k}
                                       for r in d.itertuples()], "source_id": sid})
        out = self._merge(ev, turn)
        out.content += ("\nThis is a region overview. If the user asked about 'my district', ask which district "
                        "of this region they mean.")
        return out

    def _place_index(self):
        if self._places is None:
            p = self.e.store.frames.get("osm_places")
            rows = []
            if p is not None:
                for r in p.itertuples():
                    for nm in {r.name, getattr(r, "name_uz", None), getattr(r, "name_ru", None)}:
                        if isinstance(nm, str) and nm.strip():
                            rows.append((translit_key(nm), nm, r.kind, float(r.lat), float(r.lon)))
            self._places = rows
        return self._places

    def _nominatim(self, q: str, bbox) -> list[dict]:
        if settings.data_mode == "offline":
            return []
        try:
            import httpx

            from etl.geocode import connect
            from etl.http import USER_AGENT
        except Exception:  # noqa: BLE001
            return []
        params = {"q": q, "format": "jsonv2", "limit": "3", "countrycodes": "uz", "addressdetails": "0"}
        if bbox:
            x0, y0, x1, y1 = bbox
            params["viewbox"] = f"{x0},{y1},{x1},{y0}"
            params["bounded"] = "1"
        ck = json.dumps(params, sort_keys=True, ensure_ascii=False)
        try:
            con = connect()
        except Exception:  # noqa: BLE001
            con = None
        try:
            if con is not None:
                row = con.execute("SELECT status, response FROM nominatim_cache WHERE cache_key=?", (ck,)).fetchone()
                if row is not None:
                    return json.loads(row[1]) if row[0] == 200 else []
            with _nominatim_lock:  # Nominatim qoidasi: soniyasiga 1 tadan ko'p emas
                wait = 1.1 - (time.time() - _nominatim_last[0])
                if wait > 0:
                    time.sleep(wait)
                _nominatim_last[0] = time.time()
                resp = httpx.get("https://nominatim.openstreetmap.org/search", params=params, timeout=8.0,
                                 headers={"User-Agent": USER_AGENT, "Accept-Language": "uz,ru,en"})
            data = resp.json() if resp.status_code == 200 else []
            if con is not None and resp.status_code == 200:
                con.execute("INSERT OR REPLACE INTO nominatim_cache VALUES (?,?,?,?,?,?)",
                            (ck, q, ck, 200, json.dumps(data, ensure_ascii=False), time.strftime("%Y-%m-%dT%H:%M:%S")))
                con.commit()
            return data if isinstance(data, list) else []
        except Exception as e:  # noqa: BLE001
            log.info("nominatim: %s", type(e).__name__)
            return []
        finally:
            if con is not None:
                con.close()

    def t_geocode_place(self, a: dict, turn: TurnState) -> ToolOutput:
        q = _str(a.get("query"), 200)
        if not q:
            raise ToolInputError("query is empty")
        did = _str(a.get("district_id"), 120)
        loc = self.e.loc
        row = loc.district_row(did) if did else None
        bbox = json.loads(row.bbox) if row is not None and isinstance(row.bbox, str) else None
        # 1) mahalliy OSM joylari (faqat aholi punktlari: shahar, qishloq, mahalla). Tuman/shahar nomi va joy turi so'zlari
        #    («ko'chasi», «maydoni», «bozori»...) olib tashlanadi — aks holda «Registon maydoni, Samarqand» so'rovida
        #    shahar markazi «topilib» qolardi.
        local: list[dict] = []
        idx = self._place_index()
        drop = set(_GEO_GENERIC)
        for r in ([row] if row is not None else []) + [loc.district_row(x.district_id) for x in loc.find_districts(q)[:3]]:
            if r is not None:
                drop |= set(translit_key(f"{r.district} {r.region}").split())
        raw = translit_key(re.sub(r"\b(yonida|oldida|atrofida|ro.parasida|рядом с|около|возле)\b", " ", q, flags=re.I))
        key = " ".join(w for w in raw.split() if w not in drop)
        if idx and key:
            keys = [r[0] for r in idx]
            for _k, score, i in process.extract(key, keys, scorer=fuzz.WRatio, limit=12):
                if score < 86:
                    continue
                k, nm, kind, lat, lon = idx[i]
                # qisqa nom so'rovning bir bo'lagiga «yopishib» qolmasin: «Registon maydoni» ≠ «May» qishlog'i.
                # Joy nomining so'zlari so'rovda butunicha bo'lishi kerak.
                if fuzz.token_set_ratio(key, k) < 90 and fuzz.ratio(key, k) < 86:
                    continue
                if bbox and not (bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]):
                    continue
                local.append({"name": nm, "kind": kind, "lat": lat, "lon": lon, "source": "OpenStreetMap (places)"})
                if len(local) >= 3:
                    break

        # 2) Nominatim (internet bo'lsa; natija keshlanadi). Ko'cha, maydon, bozor kabi joylar aholi punktlari ro'yxatida
        #    yo'q — ular uchun avval Nominatim, keyin mahalliy natija.
        def nominatim() -> list[dict]:
            out = []
            q2 = q + (f", {row.district}" if row is not None else "")
            for h in self._nominatim(q2, bbox)[:3]:
                try:
                    out.append({"name": h.get("display_name", q).split(",")[0], "kind": h.get("type") or h.get("category"),
                                "lat": float(h["lat"]), "lon": float(h["lon"]), "source": "OpenStreetMap (Nominatim)"})
                except (KeyError, TypeError, ValueError):
                    continue
            return out

        if _GEO_LANDMARK.search(q):
            found = nominatim() or local
        else:
            found = local or nominatim()
        ev = Evidence("location", turn.lang)
        if not found:
            return ToolOutput(f"NOT_FOUND: place {q!r} was not found. Ask the user for a nearby landmark, street or "
                              "mahalla name, or to tap the point on the map.", texts=[q])
        sid = ev.add_source({"key": "osm", "type": "osm", "title": "OpenStreetMap",
                             "detail": "© OpenStreetMap contributors (ODbL)", "url": "https://www.openstreetmap.org/copyright",
                             "updated": self.e.updated().get("osm_places")})
        for f in found:
            d2 = loc.district_of_point(f["lat"], f["lon"])
            r2 = loc.district_row(d2) if d2 else None
            where = f"{r2.district} ({r2.region}), district_id={d2}" if r2 is not None else "district unknown"
            ev.add_fact(f"«{f['name']}» ({f['kind']}): lat {f['lat']:.6f}, lon {f['lon']:.6f}; {where}; {f['source']}.",
                        sid, [round(f["lat"], 6), round(f["lon"], 6)], names=[f["name"]])
        out = self._merge(ev, turn)
        out.content += "\nIf one candidate clearly matches, call find_nearby with its coordinates; otherwise ask the user which one."
        return out

    def t_find_nearby(self, a: dict, turn: TurnState) -> ToolOutput:
        lat = _num(a.get("lat"), 37.0, 46.0)
        lon = _num(a.get("lon"), 55.0, 74.0)
        if lat is None or lon is None:
            raise ToolInputError("lat and lon are required")
        label = _str(a.get("label"), 120)
        did = self.e.loc.district_of_point(lat, lon)
        if not did:
            return ToolOutput("NOT_FOUND: this point is outside the districts in our database. Ask the user to check the point.")
        ev = Evidence("location", turn.lang)
        self.e.location_evidence(ev, did, (lat, lon), False)
        out = self._merge(ev, turn)
        card = next((c for c in out.cards if c.get("type") == "location"), None)
        if card:
            out.patch = self._location_patch(card, label)
        return out

    # -------------------------------------------------- xarajat
    def t_cost_calculator(self, a: dict, turn: TurnState) -> ToolOutput:
        inp = {
            "building": _enum(a.get("building"), {"own", "rent", "buy"}),
            "rent_month": _num(a.get("rent_month"), 0), "buy_price": _num(a.get("buy_price"), 0),
            "area_m2": _num(a.get("area_m2"), 0, 100000), "renovation": _num(a.get("renovation"), 0),
            "equipment": _num(a.get("equipment"), 0), "staff_count": _num(a.get("staff_count"), 0, 1000),
            "salary": _num(a.get("salary"), 0), "groups": _groups(a.get("groups")) or [],
            "qty_per_item": _num(a.get("qty_per_item"), 0, 100000), "utilities": _num(a.get("utilities"), 0),
            "hours": _enum(a.get("hours"), {"normal", "24/7"}),
            "lat": _num(a.get("lat"), 37.0, 46.0), "lon": _num(a.get("lon"), 55.0, 74.0),
        }
        did, _amb, _reg = self._resolve_district(_str(a.get("place")), _str(a.get("district_id")), turn)
        inp["district_id"] = did or turn.district_id
        err = self._charge(turn, "cost_report")
        if err:
            return ToolOutput(err, is_error=True)
        res = clean(self.e.cost_result(inp, turn.lang))
        return self._cost_output(res, inp, turn)

    def _cost_output(self, res: dict, inp: dict, turn: TurnState) -> ToolOutput:
        ru = turn.lang == "ru"
        lang = turn.lang
        ev = Evidence("cost", lang)

        def src_id(src) -> str:
            srcs = src if isinstance(src, list) else [src]
            sid = None
            for s in srcs:
                if not s:
                    continue
                key = f"{s.get('type')}:{s.get('title')}:{s.get('article') or s.get('detail') or ''}"
                sid0 = ev.add_source({"key": key, "type": s.get("type"), "title": s.get("title"), "number": s.get("number"),
                                      "date": s.get("date"), "detail": s.get("article") or s.get("detail"),
                                      "url": s.get("url"), "updated": s.get("updated")})
                sid = sid or sid0
            if sid is None:
                sid = ev.add_source({"key": "user:inputs", "type": "user",
                                     "title": "Siz kiritgan ma'lumotlar" if not ru else "Ваши данные"})
            return sid

        for part, word in (("initial", "Bir martalik" if not ru else "Единовременно"),
                           ("monthly", "Oylik" if not ru else "Ежемесячно")):
            for r in res.get(part) or []:
                note = f"; {r['note']}" if r.get("note") else ""
                ev.add_fact(f"{word}: {r['label']} — {fmt_money(r['amount'], lang)} ({r['tag_label']}{note}).",
                            src_id(r.get("source")), [r["amount"]])
        tot = res.get("totals") or {}
        if ru:
            ev.add_fact(f"Итого единовременно: {fmt_money(tot.get('initial'), lang)}, из них официальные платежи: "
                        f"{fmt_money(tot.get('initial_official'), lang)}. Итого ежемесячно: {fmt_money(tot.get('monthly'), lang)}.",
                        ev.sources[0]["id"] if ev.sources else src_id(None),
                        [tot.get("initial") or 0, tot.get("initial_official") or 0, tot.get("monthly") or 0])
        else:
            ev.add_fact(f"Jami bir martalik xarajat: {fmt_money(tot.get('initial'))}, shundan rasmiy to'lovlar: "
                        f"{fmt_money(tot.get('initial_official'))}. Jami oylik xarajat: {fmt_money(tot.get('monthly'))}.",
                        ev.sources[0]["id"] if ev.sources else src_id(None),
                        [tot.get("initial") or 0, tot.get("initial_official") or 0, tot.get("monthly") or 0])
        off = res.get("official") or {}
        if off.get("min_area_m2"):
            ev.add_fact((f"Минимальная общая площадь аптеки по лицензионным требованиям: {fmt_num(off['min_area_m2'])} м²." if ru
                         else f"Litsenziya talabi bo'yicha dorixonaning minimal jami maydoni: {fmt_num(off['min_area_m2'])} m²."),
                        ev.sources[0]["id"] if ev.sources else src_id(None), [off["min_area_m2"]])
        if res.get("missing"):
            ev.add_fact(("Не указано (не вошло в итог): " if ru else "Kiritilmagan (jamiga kirmagan): ")
                        + ", ".join(str(m) for m in res["missing"]) + ".", src_id(None))
        for w in res.get("warnings") or []:
            ev.add_fact(w["text"], src_id(w.get("source")))
        lite = {k: v for k, v in res.items() if k != "location"}
        loc = res.get("location") or {}
        if loc.get("stats"):
            st = loc["stats"]
            lite["location"] = {"stats": {k: st.get(k) for k in ("district_id", "district", "region", "pharmacies_count",
                                                                 "pharmacies_per_10k", "region_per_10k", "population")},
                                "assess": loc.get("assess"), "nearby": loc.get("nearby")}
        ev.cards.append({"type": "cost", "result": lite})
        out = self._merge(ev, turn)
        out.content += ("\nSummarise the totals and the official lines; list what is missing and ask the user for "
                        "those numbers if they want a fuller estimate. Do not add numbers yourself.")
        out.patch = {"cost": {"totals": tot, "missing": res.get("missing") or [],
                              "initial": [_cost_line(r) for r in res.get("initial") or []],
                              "monthly": [_cost_line(r) for r in res.get("monthly") or []],
                              "inputs": {k: v for k, v in inp.items() if v not in (None, [], "")}},
                     "building": {k: v for k, v in (("type", inp.get("building")), ("area_m2", inp.get("area_m2")),
                                                    ("rent_month", inp.get("rent_month")), ("buy_price", inp.get("buy_price")))
                                  if v is not None}}
        if inp.get("groups"):
            out.patch["assortment"] = {"groups": inp["groups"]}
        return out

    # -------------------------------------------------- pasport
    def t_save_to_passport(self, a: dict, turn: TurnState) -> ToolOutput:
        patch: dict = {}
        loc = {k: v for k, v in (("label", _str(a.get("place_text"), 200)), ("district_id", _str(a.get("district_id"), 120)),
                                 ("lat", _num(a.get("lat"), 37.0, 46.0)), ("lon", _num(a.get("lon"), 55.0, 74.0))) if v is not None}
        if loc.get("district_id") and self.e.loc.district_row(loc["district_id"]) is None:
            loc.pop("district_id")
        if loc.get("district_id"):
            r = self.e.loc.district_row(loc["district_id"])
            loc.update({"district": r.district, "region": r.region})
        if loc:
            patch["location"] = loc
        b = {k: v for k, v in (("type", _enum(a.get("building"), {"own", "rent", "buy"})),
                               ("area_m2", _num(a.get("area_m2"), 0, 100000)), ("rent_month", _num(a.get("rent_month"), 0)),
                               ("buy_price", _num(a.get("buy_price"), 0))) if v is not None}
        if b:
            patch["building"] = b
        g = _groups(a.get("groups"))
        if g:
            patch["assortment"] = {"groups": g}
        s = {k: v for k, v in (("staff_count", _num(a.get("staff_count"), 0, 1000)), ("salary", _num(a.get("salary"), 0)),
                               ("hours", _enum(a.get("hours"), {"normal", "24/7"}))) if v is not None}
        if s:
            patch["staff"] = s
        budget = _num(a.get("budget"), 0)
        if budget is not None:
            patch["budget"] = budget
        notes = _str(a.get("notes"), 400)
        if notes:
            patch["notes"] = notes
        if not patch:
            return ToolOutput("Nothing to save: all fields were null.")
        return ToolOutput("SAVED to the pharmacy passport: " + json.dumps(patch, ensure_ascii=False) +
                          ". Continue the conversation; you don't need to mention saving every time.", patch=patch)
