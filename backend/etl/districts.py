"""Tumanlar ma'lumotnomasi: dorixonalar ro'yxatidagi tuman <-> siat (SOATO) <-> OSM chegarasi.

Natija jadvali `districts`:
  region, district (ro'yxatdagi nom), district_key, soato, name_ru, osm_id, geojson, markaz, bbox,
  aholi (oxirgi yil), dorixonalar soni, 10 ming aholiga dorixonalar, viloyat o'rtachasi va h.k.
"""
from __future__ import annotations

import json
import math
import re
import time

import pandas as pd
from rapidfuzz import fuzz, process
from shapely.geometry import Point, shape

from app.textnorm import place_base, place_key, region_key
from etl.osm import geom_to_geojson

KIND_WORDS_OSM = ("shahri", "shahar", "city", "город", "шаҳри")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _clean_osm_base(b: str) -> str:
    b = re.sub(r"\([^)]*\)", " ", b)
    b = re.sub(r"\b(rayoni|rayon|rayonı|district|hokimiyati|qalasi|qalası|hakimiyati|hakimiyatı|tumani)\b", " ", b)
    return re.sub(r"\s+", " ", b).strip()


def _osm_bases(row) -> list[tuple[str, str]]:
    """OSM obyektining barcha nomlari (uz, asosiy, en, ru) bo'yicha (asos, tur) ro'yxati."""
    out: list[tuple[str, str]] = []
    for n in [row.get("name_uz"), row.get("name"), row.get("name_en"), row.get("name_ru")]:
        if isinstance(n, str) and n.strip():
            raw = n.lower()
            b, k = place_base(n)
            if re.search(r"\b(qalas[iı]|hokimiyati|горхокимият|город)\b", raw) or "qalası" in raw:
                k = "shahar"
            if re.search(r"(ский|цкий) район|район\b", raw):
                b = re.sub(r"(inskii|tskii|skii|skiy|ii)$", "", place_base(raw.replace("район", ""))[0]).strip()
                k = "tuman"
            b = _clean_osm_base(b)
            if b:
                out.append((b, k))
    return out


def _name_score(base: str, kind: str, region: str, cand_bases: list[tuple[str, str]]) -> float:
    best = 0.0
    for b, k in cand_bases:
        s = max(fuzz.ratio(base, b), fuzz.ratio(base, b.replace("w", "v")))
        if k == kind or region == "Toshkent shahri":
            s += 8
        else:
            s -= 25  # shahar <-> tuman almashmasin (shahar ko'pincha tuman ichida)
        best = max(best, s)
    return best


def match_districts(
    pharmacies: pd.DataFrame, siat: pd.DataFrame, boundaries: pd.DataFrame | None,
    places: pd.DataFrame | None = None,
) -> pd.DataFrame:
    fetched = _now()
    # 1) ro'yxatdagi tumanlar
    ph_d = (
        pharmacies.groupby(["region", "district", "district_key"]).size().rename("pharmacies_count").reset_index()
    )

    # 2) siat tumanlari (aholi jadvalidan)
    pop = siat[(siat.indicator == "population") & (siat.level == "district")]
    siat_d = pop.groupby(["soato"]).agg(region=("region", "first"), name_uz=("name_uz", "first"),
                                        name_ru=("name_ru", "first"), district_key=("district_key", "first")).reset_index()

    rows = []
    used_soato: set[str] = set()
    for _, r in ph_d.iterrows():
        cand = siat_d[siat_d.region == r.region]
        soato = name_ru = siat_name = None
        exact = cand[cand.district_key == r.district_key]
        if len(exact) == 1:
            s = exact.iloc[0]
        else:
            base, kind = place_base(r.district)
            choices = {row.soato: place_base(row.name_uz)[0] for row in cand.itertuples()
                       if place_base(row.name_uz)[1] == kind}
            s = None
            if choices:
                best = process.extractOne(base, choices, scorer=fuzz.ratio)
                if best and best[1] >= 80:
                    s = cand[cand.soato == best[2]].iloc[0]
        if s is not None:
            soato, name_ru, siat_name = s.soato, s.name_ru, s.name_uz
            used_soato.add(soato)
        rows.append({"region": r.region, "district": r.district, "district_key": r.district_key,
                     "pharmacies_count": int(r.pharmacies_count), "soato": soato, "name_ru": name_ru,
                     "siat_name": siat_name})
    # ro'yxatda dorixonasi yo'q siat tumanlari ham qo'shiladi (0 dorixona)
    for row in siat_d.itertuples():
        if row.soato not in used_soato:
            rows.append({"region": row.region, "district": row.name_uz, "district_key": row.district_key,
                         "pharmacies_count": 0, "soato": row.soato, "name_ru": row.name_ru, "siat_name": row.name_uz})
    d = pd.DataFrame(rows)

    # 3) siat ko'rsatkichlari: har bir ko'rsatkichning eng so'nggi qiymati
    def latest(ind: str) -> pd.DataFrame:
        x = siat[(siat.indicator == ind) & (siat.level == "district") & siat.value.notna()]
        x = x.sort_values("year").groupby("soato").tail(1)
        return x[["soato", "value", "year"]].rename(columns={"value": ind, "year": f"{ind}_year"})

    for ind in ["population", "avg_wage", "hospitals", "polyclinics", "doctors"]:
        d = d.merge(latest(ind), on="soato", how="left")
    d["population_people"] = (d["population"] * 1000).round()
    d["pharmacies_per_10k"] = d.apply(
        lambda r: round(r.pharmacies_count / r.population_people * 10000, 2)
        if r.population_people and r.population_people > 0 else None,
        axis=1,
    )
    # viloyat o'rtachasi = viloyat dorixonalari / viloyat aholisi
    reg_pop = siat[(siat.indicator == "population") & (siat.level == "region") & siat.value.notna()]
    reg_pop = reg_pop.sort_values("year").groupby("region").tail(1)[["region", "value", "year"]]
    reg_ph = pharmacies.groupby("region").size().rename("region_pharmacies").reset_index()
    reg = reg_ph.merge(reg_pop, on="region", how="left")
    reg["region_per_10k"] = (reg.region_pharmacies / (reg.value * 1000) * 10000).round(2)
    d = d.merge(reg[["region", "region_pharmacies", "region_per_10k"]], on="region", how="left")

    # 4) OSM chegaralari
    d["osm_id"] = None
    d["geojson"] = None
    d["center_lat"] = None
    d["center_lon"] = None
    d["bbox"] = None
    d["area_km2"] = None
    if boundaries is not None and len(boundaries):
        regs = boundaries[boundaries.admin_level == 4].copy()
        regs["region"] = regs.apply(lambda r: r.region if isinstance(r.region, str) else region_key(r.name_uz or r.name), axis=1)
        dist = boundaries[boundaries.admin_level == 6].copy()

        def region_of(geom):
            c = geom.representative_point()
            for rr in regs.itertuples():
                if rr.geom.contains(c):
                    return rr.region
            return None

        dist["region"] = dist.geom.apply(region_of)
        dist_bases = {c.osm_id: _osm_bases(c._asdict()) for c in dist.itertuples()}
        # Global ochko'z moslash: eng yuqori ball juftliklari birinchi biriktiriladi
        pairs = []
        for i, r in d.iterrows():
            base, kind = place_base(r.district)
            for c in dist[dist.region == r.region].itertuples():
                s = _name_score(base, kind, r.region, dist_bases[c.osm_id])
                if s >= 85:
                    pairs.append((s, i, c.osm_id))
        pairs.sort(key=lambda x: -x[0])
        used: set[int] = set()
        done: set[int] = set()
        geom_by_id = dict(zip(dist.osm_id, dist.geom))
        for s, i, oid in pairs:
            if i in done or oid in used:
                continue
            used.add(oid)
            done.add(i)
            g = geom_by_id[oid]
            minx, miny, maxx, maxy = g.bounds
            rp = g.representative_point()
            d.at[i, "osm_id"] = int(oid)
            d.at[i, "geojson"] = geom_to_geojson(g)
            d.at[i, "center_lat"] = round(rp.y, 6)
            d.at[i, "center_lon"] = round(rp.x, 6)
            d.at[i, "bbox"] = json.dumps([round(minx, 5), round(miny, 5), round(maxx, 5), round(maxy, 5)])
            lat0 = math.radians((miny + maxy) / 2)
            d.at[i, "area_km2"] = round(g.area * 111.32 * 111.32 * math.cos(lat0), 1)
    d["center_source"] = d.osm_id.apply(lambda x: "osm_boundary" if x is not None and x == x else None)

    # 5) Chegarasi topilmagan shaharlar: OSM place=city/town nuqtasi markaz sifatida
    if places is not None and len(places):
        pl = places[places.kind.isin(["city", "town"])].copy()
        pl["bases"] = pl.apply(lambda r: [_clean_osm_base(place_base(n)[0]) for n in [r["name_uz"], r["name"], r["name_ru"]]
                                          if isinstance(n, str) and n.strip()], axis=1)
        for i, r in d[d.center_lat.isna()].iterrows():
            base, _kind = place_base(r.district)
            best = None
            for p in pl.itertuples():
                s = max((fuzz.ratio(base, b) for b in p.bases), default=0)
                if s >= 88 and (best is None or s > best[0]):
                    best = (s, p)
            if best is not None:
                # viloyat ichida ekanini tekshiramiz (bir xil nomli shaharchalar bor)
                p = best[1]
                if boundaries is not None and len(boundaries):
                    reg_geom = regs[regs.region == r.region].geom
                    if len(reg_geom) and not reg_geom.iloc[0].contains(Point(p.lon, p.lat)):
                        continue
                d.at[i, "center_lat"] = round(p.lat, 6)
                d.at[i, "center_lon"] = round(p.lon, 6)
                d.at[i, "bbox"] = json.dumps([round(p.lon - 0.04, 5), round(p.lat - 0.03, 5),
                                              round(p.lon + 0.04, 5), round(p.lat + 0.03, 5)])
                d.at[i, "center_source"] = "osm_place"
    d["source"] = "Ozbekiston_dorixonalari.xlsx; siat.stat.uz (CC BY 4.0); OpenStreetMap (ODbL)"
    d["fetched_at"] = fetched
    return d


def neighbors(districts: pd.DataFrame) -> pd.DataFrame:
    """Har tuman uchun eng yaqin 3 qo'shni (chegarasi tegib turganlar ustun, keyin markaz masofasi)."""
    geoms = {}
    for r in districts.itertuples():
        if isinstance(r.geojson, str) and r.geojson:
            geoms[r.district_key + "|" + r.region] = shape(json.loads(r.geojson))
        elif r.center_lat is not None and r.center_lat == r.center_lat:
            # chegarasi yo'q shahar: markaz atrofida ~3 km doira
            geoms[r.district_key + "|" + r.region] = Point(float(r.center_lon), float(r.center_lat)).buffer(0.03)
    rows = []
    keys = list(geoms)
    for k in keys:
        g = geoms[k]
        c = g.representative_point()
        scored = []
        for k2 in keys:
            if k2 == k:
                continue
            g2 = geoms[k2]
            touch = g.buffer(0.01).intersects(g2)
            dist = c.distance(g2.representative_point())
            scored.append((0 if touch else 1, dist, k2))
        scored.sort()
        for rank, (_t, dist, k2) in enumerate(scored[:3], 1):
            dk, reg = k.split("|", 1)[0] + "|" + k.split("|")[1], k.split("|")[-1]
            rows.append({"key": k, "neighbor_key": k2, "rank": rank, "touches": _t == 0,
                         "distance_deg": round(dist, 4)})
    return pd.DataFrame(rows)


def district_id(region: str, district_key: str) -> str:
    return f"{district_key}|{region}"


__all__ = ["match_districts", "neighbors", "district_id", "place_key"]
