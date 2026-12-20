"""Dorixonalarni geokodlash — 3 qatlam, to'xtab-davom etadigan (resumable) jarayon.

Qatlamlar (aniqlik belgisi `precision`):
  1) OSM'dagi dorixona nuqtasi (amenity=pharmacy) — nomi va tumani mos kelsa        -> "uy"
  2) Nominatim: "uy raqami + ko'cha" / "ko'cha" / "MFY" — tuman chegarasi ichida     -> "uy" / "ko'cha" / "MFY"
  3) Zaxira: OSM'dagi MFY (mahalla) nuqtasi, bo'lmasa tuman markazi                -> "MFY" / "tuman"

Qoidalar (Nominatim foydalanish siyosati):
  * soniyasiga 1 so'rovdan oshmaydi (har so'rov orasida >= 1.1 s);
  * umumiy User-Agent, hech qanday shaxsiy ma'lumotsiz;
  * har bir so'rov natijasi SQLite keshga yoziladi va qayta so'ralmaydi;
  * jarayon to'xtatilsa, keyingi ishga tushishda qolgan joyidan davom etadi.

Natija: data/cache/geocode.sqlite -> `results` jadvali. Server ishga tushganda (va har 10 daqiqada)
shu jadvalni o'qib, dorixonalar koordinatalarini yangilaydi.

Ishga tushirish:
  python -m etl.geocode            # tez qatlam (bir necha soniya) + Nominatim (bir necha soat)
  python -m etl.geocode --fast     # faqat tez qatlam
  python -m etl.geocode --status   # holat
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sqlite3
import sys
import time
from pathlib import Path

import httpx
import pandas as pd
from rapidfuzz import fuzz
from shapely.geometry import Point, shape
from shapely.prepared import prep

from app.config import settings
from app.textnorm import pharmacy_name_key, translit_key
from etl.http import USER_AGENT

DB_PATH = settings.cache_dir / "geocode.sqlite"
LOG_PATH = settings.data_dir / "logs" / "geocode.log"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
MIN_INTERVAL = 1.1  # soniya: siyosat bo'yicha <= 1 so'rov/soniya
RANK = {"uy": 4, "ko'cha": 3, "MFY": 2, "tuman": 1, None: 0}
REGION_PRIORITY = ["Samarqand", "Toshkent shahri", "Toshkent viloyati"]

log = logging.getLogger("geocode")


# ---------------------------------------------------------------- SQLite

def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS nominatim_cache (
            cache_key TEXT PRIMARY KEY, query TEXT, params TEXT, status INTEGER,
            response TEXT, fetched_at TEXT);
        CREATE TABLE IF NOT EXISTS results (
            pharmacy_id TEXT PRIMARY KEY, region TEXT, district TEXT,
            lat REAL, lon REAL, precision TEXT, method TEXT, matched TEXT, query TEXT,
            nominatim_done INTEGER DEFAULT 0, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS status (key TEXT PRIMARY KEY, value TEXT);
        """
    )
    return con


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def set_status(con: sqlite3.Connection, **kv) -> None:
    for k, v in kv.items():
        con.execute("INSERT OR REPLACE INTO status(key, value) VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))
    con.commit()


def get_status(con: sqlite3.Connection) -> dict:
    return {k: json.loads(v) for k, v in con.execute("SELECT key, value FROM status")}


def load_results(path: Path = DB_PATH) -> pd.DataFrame:
    """Server uchun: geokodlash natijalari (bo'lsa)."""
    if not path.exists():
        return pd.DataFrame(columns=["pharmacy_id", "lat", "lon", "precision", "method", "matched"])
    con = sqlite3.connect(path, timeout=30)
    try:
        return pd.read_sql_query(
            "SELECT pharmacy_id, lat, lon, precision, method, matched, updated_at FROM results", con
        )
    finally:
        con.close()


# ---------------------------------------------------------------- kirish ma'lumotlari

def load_inputs():
    """Dorixonalar (Excel), tumanlar (siat+OSM), OSM dorixonalari va aholi punktlari — hammasi keshdan."""
    from etl import districts as dmod
    from etl import excel, osm, siat

    src = excel.discover()
    ph, _stats = excel.load_pharmacies(src.pharmacies)
    sv, _rep = siat.load_all()
    bnd = osm.load_boundaries()
    places = osm.load_places()
    dist = dmod.match_districts(ph, sv, bnd, places)
    osm_ph = osm.load_pharmacies()
    return ph, dist, osm_ph, places


_MFY_WORDS = re.compile(
    r"\b(mfy|mahallasi|mahalla|mahallas|dahasi|mavzesi|massivi|qishlog.?i|qishloq|ovuli|ovul|"
    r"махалласи|махалла|мфй|массив|мавзеси|квартал|kvartal|guzari|g.uzari)\b"
)
_STREET_WORDS = re.compile(
    r"\b(ko.?chasi|kuchasi|ko.?cha|kucha|shoh|tor|berk|prospekti|prospekt|shoxko.?chasi|"
    r"улица|ул|кучаси|куча|шох|проспект|пр|tupik|proezd|ko.?chas|shox|shoh ko.?chasi|"
    r"тор|берк|кўчаси|кўча)\b\.?"
)


def _mfy_key(s: str | None) -> str:
    if not isinstance(s, str) or not s.strip():
        return ""
    s = translit_key(_MFY_WORDS.sub(" ", s.lower()))
    return re.sub(r"\s+", " ", s).strip()


def street_core(s: str | None) -> str:
    """'Alisher Navoiy shoh ko'chasi' -> 'Alisher Navoiy' (Nominatim nomdagi so'zlarni qisman ham topadi)."""
    if not isinstance(s, str):
        return ""
    t = s.replace("’", "'").replace("ʻ", "'").replace("‘", "'")
    t = re.sub(r"\b\d+\s*-?\s*(tor|berk)\b", " ", t.lower())
    t = _STREET_WORDS.sub(" ", t)
    t = re.sub(r"[\"«»(),]", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .-")
    # Bosh harflar bilan (Nominatim katta-kichik harfga sezgir emas, lekin keshda chiroyli)
    return " ".join(w.capitalize() if not w[:1].isdigit() else w for w in t.split())


def _house_clean(h: str | None) -> str:
    if not isinstance(h, str):
        return ""
    return h.split("/")[0].strip()


GENERIC_NAMES = {"", "apt", "apteka", "dorixona", "аптека", "farm", "pharmacy", "dori", "darixona"}


# ---------------------------------------------------------------- 1-qatlam: tez (offline)

def fast_pass(con: sqlite3.Connection, ph: pd.DataFrame, dist: pd.DataFrame,
              osm_ph: pd.DataFrame, places: pd.DataFrame) -> dict:
    t0 = time.time()
    dmap = {(r.region, r.district_key): r for r in dist.itertuples()}
    geoms = {}
    for k, r in dmap.items():
        if isinstance(r.geojson, str):
            g = shape(json.loads(r.geojson)).buffer(0.002)
            geoms[k] = (g, prep(g))

    def inside(k, lon, lat) -> bool:
        if k in geoms:
            return geoms[k][1].contains(Point(lon, lat))
        r = dmap.get(k)
        if r is None or not isinstance(r.bbox, str):
            return False
        x0, y0, x1, y1 = json.loads(r.bbox)
        return x0 <= lon <= x1 and y0 <= lat <= y1

    osm_ph = osm_ph.copy()
    osm_ph["key"] = osm_ph.apply(
        lambda r: max([pharmacy_name_key(n) for n in [r["name"], r["name_uz"], r["name_ru"]] if isinstance(n, str)],
                      key=len, default=""), axis=1)
    osm_ph = osm_ph[~osm_ph.key.isin(GENERIC_NAMES) & (osm_ph.key.str.len() >= 3)]
    pl = places[places.kind.isin(["neighbourhood", "suburb", "quarter", "village", "hamlet", "locality",
                                  "isolated_dwelling", "town"])].copy()
    pl["key"] = pl.apply(lambda r: max([_mfy_key(n) for n in [r["name"], r["name_uz"], r["name_ru"]] if isinstance(n, str)],
                                       key=len, default=""), axis=1)
    pl = pl[pl.key.str.len() >= 3]

    # tuman bo'yicha nomzodlar
    by_d_ph: dict = {}
    by_d_pl: dict = {}
    for k in dmap:
        r = dmap[k]
        if isinstance(r.bbox, str):
            x0, y0, x1, y1 = json.loads(r.bbox)
            sub = osm_ph[(osm_ph.lon.between(x0 - 0.01, x1 + 0.01)) & (osm_ph.lat.between(y0 - 0.01, y1 + 0.01))]
            by_d_ph[k] = [c for c in sub.itertuples() if inside(k, c.lon, c.lat)]
            sub = pl[(pl.lon.between(x0 - 0.01, x1 + 0.01)) & (pl.lat.between(y0 - 0.01, y1 + 0.01))]
            by_d_pl[k] = [c for c in sub.itertuples() if inside(k, c.lon, c.lat)]

    # 1a) OSM dorixonasi bilan nom bo'yicha moslash (bitta OSM nuqtasi — bitta dorixona)
    claims: dict = {}
    for r in ph.itertuples():
        k = (r.region, r.district_key)
        key = r.name_key or ""
        if len(key) < 3 or key in GENERIC_NAMES:
            continue
        best = None
        for c in by_d_ph.get(k, []):
            s = fuzz.ratio(key, c.key)
            if s < 90 and len(key) >= 5 and len(c.key) >= 5:
                s = max(s, fuzz.token_set_ratio(key, c.key) - 4)
            if s >= 90 and (best is None or s > best[0]):
                best = (s, c)
        if best:
            claims.setdefault(best[1].osm_id, []).append((best[0], r, best[1]))
    osm_match: dict = {}
    for oid, lst in claims.items():
        lst.sort(key=lambda x: -x[0])
        if len(lst) == 1 or lst[0][0] > lst[1][0]:
            s, r, c = lst[0]
            osm_match[str(r.id)] = (c, s)

    rows = []
    counts = {"uy": 0, "MFY": 0, "tuman": 0, "yo'q": 0}
    existing = {pid: (prec, done) for pid, prec, done in
                con.execute("SELECT pharmacy_id, precision, nominatim_done FROM results")}
    for r in ph.itertuples():
        pid = str(r.id)
        k = (r.region, r.district_key)
        d = dmap.get(k)
        lat = lon = None
        prec = method = matched = None
        if pid in osm_match:
            c, s = osm_match[pid]
            lat, lon, prec, method = c.lat, c.lon, "uy", "osm_pharmacy"
            matched = f"OSM {c.osm_type}/{c.osm_id}: {c.name} ({s:.0f}%)"
        else:
            mk = _mfy_key(r.mfy)
            best = None
            if mk:
                for c in by_d_pl.get(k, []):
                    s = fuzz.ratio(mk, c.key)
                    if s >= 90 and (best is None or s > best[0]):
                        best = (s, c)
            if best:
                c = best[1]
                lat, lon, prec, method = c.lat, c.lon, "MFY", "osm_place"
                matched = f"OSM node/{c.osm_id}: {c.name} ({c.kind}, {best[0]:.0f}%)"
            elif d is not None and d.center_lat == d.center_lat and d.center_lat is not None:
                lat, lon, prec, method = float(d.center_lat), float(d.center_lon), "tuman", "district_center"
                matched = f"{d.district} markazi ({d.center_source})"
        counts[prec or "yo'q"] = counts.get(prec or "yo'q", 0) + 1
        old = existing.get(pid)
        if old and RANK.get(old[0], 0) > RANK.get(prec, 0):
            continue  # avval Nominatim aniqroq topgan — tegmaymiz
        rows.append((pid, r.region, r.district, lat, lon, prec, method, matched, None,
                     old[1] if old else 0, _now()))
    con.executemany(
        "INSERT OR REPLACE INTO results(pharmacy_id, region, district, lat, lon, precision, method, matched, query,"
        " nominatim_done, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    summary = {"counts": counts, "osm_pharmacy_matches": len(osm_match), "seconds": round(time.time() - t0, 1)}
    set_status(con, fast_pass=summary, fast_pass_at=_now())
    return summary


# ---------------------------------------------------------------- 2-qatlam: Nominatim

class Nominatim:
    def __init__(self, con: sqlite3.Connection):
        self.con = con
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT, "Accept-Language": "uz,ru,en"},
                                   timeout=30.0, follow_redirects=True)
        self._last = 0.0
        self.requests = 0
        self.cache_hits = 0

    def search(self, q: str, bbox: list[float] | None) -> list[dict] | None:
        params = {"q": q, "format": "jsonv2", "limit": "3", "countrycodes": "uz", "addressdetails": "0"}
        if bbox:
            x0, y0, x1, y1 = bbox
            params["viewbox"] = f"{x0},{y1},{x1},{y0}"
            params["bounded"] = "1"
        ck = json.dumps(params, sort_keys=True, ensure_ascii=False)
        row = self.con.execute("SELECT status, response FROM nominatim_cache WHERE cache_key=?", (ck,)).fetchone()
        if row is not None:
            self.cache_hits += 1
            return json.loads(row[1]) if row[0] == 200 else None
        for attempt in range(5):
            wait = MIN_INTERVAL - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                resp = self.client.get(NOMINATIM, params=params)
            except httpx.HTTPError as exc:
                log.warning("tarmoq xatosi: %s", exc)
                time.sleep(10 * (attempt + 1))
                continue
            self.requests += 1
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except ValueError:
                    data = []
                self.con.execute("INSERT OR REPLACE INTO nominatim_cache VALUES (?,?,?,?,?,?)",
                                 (ck, q, ck, 200, json.dumps(data, ensure_ascii=False), _now()))
                self.con.commit()
                return data
            if resp.status_code in (429, 503, 502, 504):
                log.warning("Nominatim %s — kutamiz", resp.status_code)
                time.sleep(60 * (attempt + 1))
                continue
            if resp.status_code == 403:
                raise PermissionError("Nominatim 403 (bloklangan) — jarayon to'xtatildi")
            self.con.execute("INSERT OR REPLACE INTO nominatim_cache VALUES (?,?,?,?,?,?)",
                             (ck, q, ck, resp.status_code, "[]", _now()))
            self.con.commit()
            return None
        return None


def _precision_of(hit: dict) -> str | None:
    at = (hit.get("addresstype") or hit.get("type") or "").lower()
    cat = (hit.get("category") or hit.get("class") or "").lower()
    if at in {"house", "building"} or cat == "building" or (cat == "amenity" and at not in {"road"}):
        return "uy"
    if cat == "highway" or at in {"road", "street", "pedestrian"}:
        return "ko'cha"
    # shahar/shaharcha (town, city) MFY emas — u tuman markazi darajasidagi nuqta
    if at in {"neighbourhood", "suburb", "quarter", "village", "hamlet", "isolated_dwelling", "locality",
              "city_block"}:
        return "MFY"
    return None


def _name_ok(hit: dict, key: str, target: str) -> bool:
    """Natija nomi so'ralgan ko'cha/MFY nomiga o'xshashmi (masalan, "2 Bulung'ur" -> "Bog'i baland 2-ko'cha" emas)."""
    names = [hit.get("name") or ""]
    dn = (hit.get("display_name") or "").split(",")
    names += [x for x in dn[:2]]
    for n in names:
        if not n.strip():
            continue
        nk = translit_key(_MFY_WORDS.sub(" ", street_core(n).lower())) if target == "MFY" else translit_key(street_core(n))
        nk = re.sub(r"\s+", " ", nk).strip()
        if not nk:
            continue
        if fuzz.ratio(key, nk) >= 85 or fuzz.token_set_ratio(key, nk) >= 90:
            return True
    return False


def nominatim_pass(con: sqlite3.Connection, ph: pd.DataFrame, dist: pd.DataFrame, limit: int | None = None) -> dict:
    nm = Nominatim(con)
    dmap = {(r.region, r.district_key): r for r in dist.itertuples()}
    gmap = {}
    for k, r in dmap.items():
        if isinstance(r.geojson, str):
            g = shape(json.loads(r.geojson)).buffer(0.003)
            gmap[k] = prep(g)
    todo = {pid: prec for pid, prec in con.execute(
        "SELECT pharmacy_id, precision FROM results WHERE nominatim_done=0 AND COALESCE(method,'')<>'osm_pharmacy'")}
    pri = {r: i for i, r in enumerate(REGION_PRIORITY)}
    ph = ph.copy()
    ph["pid"] = ph.id.astype(str)
    ph = ph[ph.pid.isin(todo)]
    ph["_p"] = ph.region.map(lambda r: pri.get(r, len(pri)))
    ph["_r"] = ph.pid.map(lambda p: RANK.get(todo.get(p), 0))
    ph = ph.sort_values(["_p", "region", "_r", "district"])
    total = len(ph)
    set_status(con, state="running", nominatim_total=total, nominatim_started_at=_now())
    done = improved = 0
    t0 = time.time()
    for r in ph.itertuples():
        if limit is not None and done >= limit:
            break
        k = (r.region, r.district_key)
        d = dmap.get(k)
        bbox = json.loads(d.bbox) if d is not None and isinstance(d.bbox, str) else None
        if bbox:  # chegarani biroz kengaytiramiz
            bbox = [bbox[0] - 0.01, bbox[1] - 0.01, bbox[2] + 0.01, bbox[3] + 0.01]
        cur = todo.get(r.pid)
        street = street_core(r.street)
        skey = translit_key(street)
        house = _house_clean(r.house)
        mfy = r.mfy.strip() if isinstance(r.mfy, str) and r.mfy.strip() else ""
        mkey = _mfy_key(mfy)
        best = None

        def ask(q: str, target: str, key: str):
            """Bitta so'rov: faqat nomi mos va tuman ichidagi, kutilgan turdagi natija qabul qilinadi."""
            nonlocal best
            hits = nm.search(q, bbox) or []
            for h in hits:
                p = _precision_of(h)
                if p is None:
                    continue
                if target == "MFY" and p != "MFY":
                    continue  # "Guliston ko'chasi" — bu Guliston MFY emas
                if target == "ko'cha" and p != "ko'cha":
                    continue  # "Ibn Sino nomidagi texnikum" — bu Ibn Sino ko'chasi emas
                if target == "uy" and p not in ("uy", "ko'cha"):
                    continue
                if RANK[p] > RANK[target]:
                    p = target
                if not _name_ok(h, key, target):
                    continue
                lat, lon = float(h["lat"]), float(h["lon"])
                if k in gmap and not gmap[k].contains(Point(lon, lat)):
                    continue
                if best is None or RANK[p] > RANK[best[0]]:
                    best = (p, lat, lon, h.get("display_name", "")[:200], q)

        try:
            if street and len(skey) >= 3:
                ask(street, "ko'cha", skey)
                if best and house:
                    ask(f"{house} {street}", "uy", skey)
            if (best is None or RANK[best[0]] < RANK["ko'cha"]) and mfy and len(mkey) >= 3 \
                    and RANK.get(cur, 0) < RANK["MFY"]:
                ask(mfy, "MFY", mkey)
        except PermissionError as exc:
            log.error(str(exc))
            set_status(con, state="blocked", error=str(exc), stopped_at=_now())
            return {"state": "blocked", "done": done}
        if best and RANK[best[0]] > RANK.get(cur, 0):
            con.execute(
                "UPDATE results SET lat=?, lon=?, precision=?, method='nominatim', matched=?, query=?,"
                " nominatim_done=1, updated_at=? WHERE pharmacy_id=?",
                (best[1], best[2], best[0], best[3], best[4], _now(), r.pid))
            improved += 1
        else:
            con.execute("UPDATE results SET nominatim_done=1, updated_at=? WHERE pharmacy_id=?", (_now(), r.pid))
        done += 1
        if done % 25 == 0:
            con.commit()
            rate = done / max(time.time() - t0, 1)
            eta = (total - done) / rate if rate else None
            set_status(con, nominatim_done=done, nominatim_improved=improved, requests=nm.requests,
                       cache_hits=nm.cache_hits, last_region=r.region,
                       eta_minutes=round(eta / 60) if eta else None, updated_at=_now())
            log.info("%d/%d tayyor, %d aniqlashtirildi, %d so'rov, %s", done, total, improved, nm.requests, r.region)
    con.commit()
    state = "finished" if limit is None or done < limit else "paused"
    set_status(con, state=state, nominatim_done=done, nominatim_improved=improved, requests=nm.requests,
               cache_hits=nm.cache_hits, finished_at=_now())
    return {"state": state, "done": done, "improved": improved, "requests": nm.requests}


def precision_summary(con: sqlite3.Connection) -> dict:
    return {p or "yo'q": n for p, n in con.execute(
        "SELECT precision, COUNT(*) FROM results GROUP BY precision ORDER BY COUNT(*) DESC")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Novda AI: dorixonalarni geokodlash")
    ap.add_argument("--fast", action="store_true", help="faqat tez (offline) qatlam")
    ap.add_argument("--status", action="store_true", help="holatni ko'rsatish")
    ap.add_argument("--limit", type=int, default=None, help="Nominatim uchun dorixonalar soni chegarasi")
    a = ap.parse_args(argv)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8"), logging.StreamHandler(sys.stdout)])
    con = connect()
    if a.status:
        print(json.dumps({"status": get_status(con), "precision": precision_summary(con)}, ensure_ascii=False, indent=1))
        return 0
    if settings.data_mode == "offline" and not a.fast:
        log.info("DATA_MODE=offline — Nominatim o'tkazib yuboriladi, faqat tez qatlam")
        a.fast = True
    log.info("kirish ma'lumotlari yuklanmoqda (keshdan)...")
    ph, dist, osm_ph, places = load_inputs()
    s = fast_pass(con, ph, dist, osm_ph, places)
    log.info("tez qatlam: %s", s)
    if not a.fast:
        res = nominatim_pass(con, ph, dist, a.limit)
        log.info("Nominatim: %s", res)
    log.info("aniqlik bo'yicha: %s", precision_summary(con))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
