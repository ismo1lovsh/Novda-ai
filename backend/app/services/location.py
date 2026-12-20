"""Joy tanlash: tumanni matndan aniqlash, zichlik ko'rsatkichlari, nuqta atrofidagi dorixona/shifoxonalar, xarita."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from rapidfuzz import fuzz
from shapely.geometry import Point, shape
from shapely.prepared import prep

from app.textnorm import basic, has_cyrillic, place_base, uz_cyr_to_lat

PRECISE = {"uy", "ko'cha"}
PRECISION_LABEL = {
    "uz": {"uy": "uy aniqligida", "ko'cha": "ko'cha aniqligida", "MFY": "MFY (mahalla) aniqligida",
           "tuman": "tuman markazi (taxminiy)"},
    "ru": {"uy": "точность: дом", "ko'cha": "точность: улица", "MFY": "точность: махалля",
           "tuman": "центр района (приблизительно)"},
}
CITY_WORDS = r"(shahri|shahar|shahrida|shahridagi|shahrida|shahriga|shahrining|город\w*|city|shaxri\w*|шаҳри\w*|шаҳар\w*)"
TUMAN_WORDS = r"(tumani|tuman|tumanida|tumanidagi|tumaniga|tumanining|район\w*|rayon\w*|туман\w*)"


def _norm_text(text: str) -> str:
    s = basic(text)
    if has_cyrillic(s):
        s = basic(uz_cyr_to_lat(s))
    s = re.sub(r"['’ʻ`‘]", "", s)
    s = re.sub(r"[^a-z0-9 \-]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = p2 - p1
    dl = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


@dataclass
class DistrictRef:
    district_id: str
    region: str
    district: str
    kind: str
    ambiguous: bool = False
    matched_text: str = ""


@dataclass
class LocationService:
    districts: pd.DataFrame
    neighbors: pd.DataFrame
    pharmacies: pd.DataFrame
    osm_pharmacies: pd.DataFrame
    health: pd.DataFrame
    regions_geo: pd.DataFrame | None = None
    places: pd.DataFrame | None = None
    _aliases: list = field(default_factory=list)
    _geoms: dict = field(default_factory=dict)

    def __post_init__(self):
        d = self.districts
        for r in d.itertuples():
            names = {r.district}
            if isinstance(r.siat_name, str):
                names.add(r.siat_name)
            bases = set()
            kind = place_base(r.district)[1]
            for n in names:
                b, _k = place_base(n)
                if b:
                    bases.add(b)
            if isinstance(r.name_ru, str):
                b = place_base(r.name_ru.replace("район", "").replace("Город", "").replace("город", ""))[0]
                b = re.sub(r"(inskii|skii|tskii|skiy|ii|iy)$", "", b).strip()
                if len(b) >= 4:
                    bases.add(b)
            for b in bases:
                self._aliases.append((b, kind, r.district_id, r.region, r.district))
            if isinstance(r.geojson, str):
                g = shape(json.loads(r.geojson))
                self._geoms[r.district_id] = (g, prep(g))
        self._aliases.sort(key=lambda x: -len(x[0]))  # uzun nomlar birinchi ("yangi namangan" > "namangan")
        self.regions = sorted(d.region.dropna().unique().tolist())
        self._region_keys = {}
        for reg in self.regions:
            b = place_base(reg)[0]
            self._region_keys[reg] = b
        # aniq nuqtali dorixonalar (tezkor qidiruv uchun massivlar)
        ph = self.pharmacies
        self._ph_lat = ph["lat"].to_numpy(dtype=float)
        self._ph_lon = ph["lon"].to_numpy(dtype=float)
        h = self.health
        self._h_lat = h["lat"].to_numpy(dtype=float)
        self._h_lon = h["lon"].to_numpy(dtype=float)
        o = self.osm_pharmacies
        self._o_lat = o["lat"].to_numpy(dtype=float)
        self._o_lon = o["lon"].to_numpy(dtype=float)

    def refresh_points(self, pharmacies: pd.DataFrame) -> None:
        self.pharmacies = pharmacies
        self._ph_lat = pharmacies["lat"].to_numpy(dtype=float)
        self._ph_lon = pharmacies["lon"].to_numpy(dtype=float)

    # ------------------------------------------------------------------ matndan tuman
    def find_districts(self, text: str, region_hint: str | None = None) -> list[DistrictRef]:
        t = " " + _norm_text(text) + " "
        found: list[DistrictRef] = []
        used_spans: list[tuple[int, int]] = []
        for base, kind, did, region, name in self._aliases:
            for m in re.finditer(r"(?<![a-z0-9])" + re.escape(base) + r"([a-z]{0,7})(?![a-z0-9])", t):
                span = (m.start(), m.end())
                if any(not (span[1] <= a or span[0] >= b) for a, b in used_spans):
                    continue
                after = t[m.end(): m.end() + 22]
                suffix = m.group(1)
                if re.match(r"\s*(viloyat\w*|oblast\w*|области|vil\b)", after) or suffix.startswith("viloyat"):
                    continue  # "Toshkent viloyati" — bu viloyat, tuman emas
                said_city = bool(re.match(r"\s*" + CITY_WORDS, after)) or suffix.startswith("shah")
                said_tuman = bool(re.match(r"\s*" + TUMAN_WORDS, after)) or suffix.startswith("tuman")
                found.append(DistrictRef(did, region, name, kind, False, m.group(0).strip()))
                found[-1].__dict__["_said"] = "shahar" if said_city else ("tuman" if said_tuman else "")
                found[-1].__dict__["_span"] = span
        if not found:
            # imlo xatolari: so'zlar bo'yicha fuzzy (>= 88)
            words = t.split()
            for base, kind, did, region, name in self._aliases:
                if len(base) < 5 or " " in base:
                    continue
                for i, w in enumerate(words):
                    nxt = words[i + 1] if i + 1 < len(words) else ""
                    marked = bool(re.match(CITY_WORDS + "|" + TUMAN_WORDS, nxt))
                    thr = 80 if marked else 88
                    if len(w) >= 5 and max(fuzz.ratio(base, w), fuzz.ratio(base, w[: len(base)])) >= thr:
                        found.append(DistrictRef(did, region, name, kind, False, w))
                        found[-1].__dict__["_said"] = ""
                        found[-1].__dict__["_span"] = (0, 0)
                        break
        # bir joydagi (span) nomzodlardan: aytilgan turga (shahar/tuman) mosini tanlaymiz
        by_span: dict = {}
        for f in found:
            by_span.setdefault((f.__dict__["_span"], place_base(f.district)[0]), []).append(f)
        out: list[DistrictRef] = []
        for (_span, _b), lst in by_span.items():
            said = lst[0].__dict__["_said"]
            pick = [x for x in lst if x.kind == said] if said else []
            if not pick:
                if region_hint:
                    pick = [x for x in lst if x.region == region_hint]
                if not pick:
                    # aytilmagan: shahar birinchi (masalan, "Samarqandda" ko'pincha shahar)
                    pick = sorted(lst, key=lambda x: x.kind != "shahar")
            chosen = pick[0]
            chosen.ambiguous = len(lst) > 1 and not said
            out.append(chosen)
        # takrorlarni olib tashlash
        uniq, seen = [], set()
        for x in out:
            if x.district_id not in seen:
                seen.add(x.district_id)
                uniq.append(x)
        return uniq

    def find_region(self, text: str) -> str | None:
        """Viloyat nomi aniq aytilgan bo'lsa ("Samarqand viloyati", "Toshkent shahri", "Qoraqalpog'iston")."""
        t = " " + _norm_text(text) + " "
        if re.search(r"(?<![a-z])(toshkent|tashkent)\s+(shahri|shahrida|shahar|city|gorod)", t):
            return "Toshkent shahri"
        for reg, b in sorted(self._region_keys.items(), key=lambda x: -len(x[1])):
            if not b or reg == "Toshkent shahri":
                continue
            if re.search(r"(?<![a-z])" + re.escape(b) + r"[a-z]{0,6}\s+(viloyat\w*|oblast\w*|respublika\w*|vil)\b", t):
                return reg
            if b.startswith("qoraqalpog") and re.search(r"qoraqalpog|karakalpak", t):
                return reg
        return None

    # ------------------------------------------------------------------ ko'rsatkichlar
    def district_row(self, district_id: str) -> pd.Series | None:
        d = self.districts[self.districts.district_id == district_id]
        return d.iloc[0] if len(d) else None

    def neighbor_ids(self, district_id: str, k: int = 3) -> list[str]:
        n = self.neighbors[self.neighbors.key == district_id].sort_values("rank")
        return n.neighbor_key.head(k).tolist()

    def _osm_health_in(self, district_id: str) -> dict:
        g = self._geoms.get(district_id)
        if g is None:
            return {}
        minx, miny, maxx, maxy = g[0].bounds
        h = self.health
        sel = h[(h.lon.between(minx, maxx)) & (h.lat.between(miny, maxy))]
        inside = [g[1].contains(Point(x, y)) for x, y in zip(sel.lon, sel.lat)]
        sel = sel[inside] if len(sel) else sel
        return sel.kind.value_counts().to_dict()

    def district_stats(self, district_id: str) -> dict | None:
        r = self.district_row(district_id)
        if r is None:
            return None

        def f(v):
            return None if v is None or (isinstance(v, float) and math.isnan(v)) else v

        ph = self.pharmacies[(self.pharmacies.region == r.region) & (self.pharmacies.district_key == r.district_key)]
        prec = ph["precision"].fillna("tuman").value_counts().to_dict()
        out = {
            "district_id": district_id, "region": r.region, "district": r.district,
            "kind": place_base(r.district)[1],
            "pharmacies_count": int(r.pharmacies_count),
            "population": f(r.population_people), "population_year": f(r.population_year),
            "pharmacies_per_10k": f(r.pharmacies_per_10k),
            "region_pharmacies": f(r.region_pharmacies), "region_per_10k": f(r.region_per_10k),
            "hospitals": f(r.hospitals), "hospitals_year": f(r.hospitals_year),
            "polyclinics": f(r.polyclinics), "polyclinics_year": f(r.polyclinics_year),
            "doctors": f(r.doctors), "doctors_year": f(r.doctors_year),
            "avg_wage": f(r.avg_wage), "avg_wage_year": f(r.avg_wage_year),
            "area_km2": f(r.area_km2), "center": [f(r.center_lat), f(r.center_lon)],
            "bbox": json.loads(r.bbox) if isinstance(r.bbox, str) else None,
            "soato": r.soato, "geo_precision": prec,
            "osm_health": self._osm_health_in(district_id),
        }
        if out["pharmacies_per_10k"] and out["region_per_10k"]:
            out["ratio_to_region"] = round(out["pharmacies_per_10k"] / out["region_per_10k"], 2)
        if out["population"] and out["pharmacies_count"]:
            out["people_per_pharmacy"] = int(round(out["population"] / out["pharmacies_count"]))
        return out

    def assess(self, stats: dict, lang: str = "uz") -> dict:
        """Raqamlarga asoslangan maslahat (qaror foydalanuvchida)."""
        ratio = stats.get("ratio_to_region")
        level = None
        if ratio is not None:
            level = "low" if ratio < 0.85 else ("high" if ratio > 1.15 else "avg")
        return {"density_level": level, "ratio_to_region": ratio, "rural": stats.get("kind") == "tuman"}

    # ------------------------------------------------------------------ nuqta atrofida
    def district_of_point(self, lat: float, lon: float) -> str | None:
        p = Point(lon, lat)
        for did, (g, pg) in self._geoms.items():
            minx, miny, maxx, maxy = g.bounds
            if minx <= lon <= maxx and miny <= lat <= maxy and pg.contains(p):
                return did
        # chegarasi yo'q shaharlar: eng yaqin markaz (<= 6 km)
        d = self.districts[self.districts.center_source == "osm_place"]
        if len(d):
            dist = haversine_m(lat, lon, d.center_lat.to_numpy(float), d.center_lon.to_numpy(float))
            i = int(np.argmin(dist))
            if dist[i] < 6000:
                return d.iloc[i].district_id
        return None

    def nearby(self, lat: float, lon: float, radii=(500, 1000)) -> dict:
        rmax = max(radii)
        ph = self.pharmacies
        dist = haversine_m(lat, lon, self._ph_lat, self._ph_lon)
        prec = ph["precision"].to_numpy()
        res = {"point": [lat, lon], "radii": list(radii), "pharmacies": {}, "pharmacies_mfy": {},
               "osm_pharmacies_unmatched": {}, "health": {}}
        for r in radii:
            m = dist <= r
            res["pharmacies"][str(r)] = int(np.sum(m & np.isin(prec, list(PRECISE))))
            res["pharmacies_mfy"][str(r)] = int(np.sum(m & (prec == "MFY")))
        # OSM'dagi, ro'yxat bilan moslanmagan dorixonalar (qo'shimcha signal)
        matched_osm = set()
        gm = ph.get("geo_matched")
        if gm is not None:
            for s in gm.dropna():
                mm = re.match(r"OSM (node|way|relation)/(\d+)", s)
                if mm:
                    matched_osm.add(int(mm.group(2)))
        od = haversine_m(lat, lon, self._o_lat, self._o_lon)
        unmatched = ~self.osm_pharmacies.osm_id.isin(matched_osm).to_numpy()
        for r in radii:
            res["osm_pharmacies_unmatched"][str(r)] = int(np.sum((od <= r) & unmatched))
        hd = haversine_m(lat, lon, self._h_lat, self._h_lon)
        kinds = self.health["kind"].to_numpy()
        for r in radii:
            m = hd <= r
            res["health"][str(r)] = {k: int(np.sum(m & (kinds == k))) for k in ("hospital", "clinic", "doctors")}
        # eng yaqin 8 ta shifoxona/poliklinika
        order = np.argsort(hd)[:8]
        def _nm(v):
            return v if isinstance(v, str) and v.strip() else None

        res["nearest_health"] = [
            {"name": _nm(self.health.iloc[i]["name"]), "kind": kinds[i], "distance_m": int(hd[i]),
             "lat": float(self._h_lat[i]), "lon": float(self._h_lon[i])}
            for i in order if hd[i] <= rmax * 2
        ]
        order = np.argsort(dist)[:8]
        res["nearest_pharmacies"] = [
            {"name": ph.iloc[i]["name_display"], "distance_m": int(dist[i]), "precision": prec[i],
             "source_row": int(ph.iloc[i]["source_row"])}
            for i in order if dist[i] <= rmax and prec[i] in PRECISE
        ]
        res["district_id"] = self.district_of_point(lat, lon)
        return res

    def near_me(self, lat: float, lon: float, radius: int = 1000, limit: int = 300) -> dict:
        """«Mening yonimda»: nuqta atrofidagi dorixonalar ro'yxati (masofasi bilan).

        Aniq deb faqat «uy» va «ko'cha» aniqligidagilar sanaladi. «MFY» nuqtalari mahalla markazida turadi —
        ular alohida «taxminiy» ro'yxatda, sanoqqa qo'shilmaydi. «Tuman» aniqligidagilarning joyi noma'lum —
        faqat soni aytiladi. Nuqta hech qayerga yozilmaydi (bu funksiya faqat hisoblaydi).
        """
        ph = self.pharmacies
        dist = haversine_m(lat, lon, self._ph_lat, self._ph_lon)
        prec = ph["precision"].to_numpy()
        inr = dist <= radius

        def items(mask) -> list[dict]:
            idx = np.where(mask)[0]
            idx = idx[np.argsort(dist[idx])][:limit]
            out = []
            for i in idx:
                r = ph.iloc[int(i)]
                addr = r.get("address")
                out.append({"name": r["name_display"], "address": addr if isinstance(addr, str) and addr.strip() else None,
                            "precision": prec[i], "lat": round(float(self._ph_lat[i]), 6), "lon": round(float(self._ph_lon[i]), 6),
                            "distance_m": int(round(float(dist[i]))), "row": int(r["source_row"])})
            return out

        exact = items(inr & np.isin(prec, list(PRECISE)))
        approx = items(inr & (prec == "MFY"))
        did = self.district_of_point(lat, lon)
        district, unknown = None, 0
        if did:
            r = self.district_row(did)
            if r is not None:
                district = {"district_id": did, "name": r.district, "region": r.region}
                unknown = int(((ph.region == r.region) & (ph.district_key == r.district_key) & (ph.precision == "tuman")).sum())
        return {"radius": radius, "exact": exact, "approx": approx, "district": district, "district_unknown": unknown,
                "counts": {"exact": len(exact), "approx": len(approx)}}

    # ------------------------------------------------------------------ xarita
    def map_payload(self, district_id: str, point: tuple[float, float] | None = None, k_neighbors: int = 3) -> dict:
        ids = [district_id] + self.neighbor_ids(district_id, k_neighbors)
        feats = []
        for did in ids:
            r = self.district_row(did)
            if r is None:
                continue
            geom = json.loads(r.geojson) if isinstance(r.geojson, str) else None
            if geom is None and r.center_lat == r.center_lat:
                geom = {"type": "Point", "coordinates": [float(r.center_lon), float(r.center_lat)]}
            feats.append({
                "type": "Feature", "geometry": geom,
                "properties": {
                    "district_id": did, "name": r.district, "region": r.region, "main": did == district_id,
                    "pharmacies_count": int(r.pharmacies_count),
                    "per_10k": None if r.pharmacies_per_10k != r.pharmacies_per_10k else r.pharmacies_per_10k,
                    "population": None if r.population_people != r.population_people else int(r.population_people),
                    "region_per_10k": r.region_per_10k,
                },
            })
        main = self.district_row(district_id)
        center = point or (float(main.center_lat), float(main.center_lon))
        bbox = json.loads(main.bbox) if isinstance(main.bbox, str) else None
        return {
            "type": "map",
            "center": list(center),
            "bbox": bbox,
            "marker": list(point) if point else None,
            "circles": [500, 1000] if point else [],
            "districts": {"type": "FeatureCollection", "features": feats},
            "layers": ["pharmacies", "health", "districts"],
            "attribution": "© OpenStreetMap contributors",
        }

    def points_in_bbox(self, bbox: list[float], layers: set[str], limit: int = 3000) -> dict:
        x0, y0, x1, y1 = bbox
        out: dict = {}
        if "pharmacies" in layers:
            ph = self.pharmacies
            m = ph.lon.between(x0, x1) & ph.lat.between(y0, y1) & ph.precision.isin(list(PRECISE | {"MFY"}))
            sel = ph[m].head(limit)
            out["pharmacies"] = [
                {"lat": round(float(r.lat), 6), "lon": round(float(r.lon), 6), "name": r.name_display,
                 "address": r.address, "precision": r.precision, "row": int(r.source_row)}
                for r in sel.itertuples()
            ]
        if "health" in layers:
            h = self.health
            m = h.lon.between(x0, x1) & h.lat.between(y0, y1)
            sel = h[m].head(limit)
            out["health"] = [
                {"lat": round(float(r.lat), 6), "lon": round(float(r.lon), 6), "name": r.name, "kind": r.kind}
                for r in sel.itertuples()
            ]
        return out
