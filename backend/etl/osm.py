"""OpenStreetMap (Overpass API) ma'lumotlari, ODbL litsenziyasi, "© OpenStreetMap contributors".

Yuklanadi (bir marta, keyin data/raw/osm/ keshidan):
  - tuman va viloyat chegaralari (admin_level 4 va 6)
  - amenity=pharmacy nuqtalari
  - kasalxona, poliklinika, klinika, shifokorlar (amenity/healthcare)
  - aholi punktlari va mahallalar (place=*), MFY markazini topish uchun
"""
from __future__ import annotations

import json
import time

import pandas as pd
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, mapping
from shapely.ops import polygonize, unary_union
from shapely.validation import make_valid

from etl.http import fetch

OVERPASS = "https://overpass-api.de/api/interpreter"
AREA = '[out:json][timeout:600];area["ISO3166-1"="UZ"]["admin_level"="2"]->.a;'
LICENSE = "ODbL 1.0 (© OpenStreetMap contributors)"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


MIRRORS = [OVERPASS, "https://overpass.kumi.systems/api/interpreter"]


def _is_json(body: bytes) -> bool:
    head = body[:200].lstrip()
    if not head.startswith(b"{"):
        return False
    try:
        d = json.loads(body)
    except ValueError:
        return False
    # Overpass vaqt tugasa ham 200 + "remark" qaytaradi
    remark = str(d.get("remark", ""))
    return "runtime error" not in remark.lower()


def overpass(query: str) -> dict:
    last: Exception | None = None
    for _round in range(2):
        for url in MIRRORS:
            try:
                body = fetch(
                    url, "osm", method="POST", data={"data": query}, suffix=".json",
                    timeout=900, retries=3, validate=_is_json,
                )
                return json.loads(body)
            except Exception as exc:  # noqa: BLE001
                last = exc
        time.sleep(30)
    raise RuntimeError(f"Overpass javob bermadi: {last}")


# ------------------------------------------------------------------ chegaralar

def _relation_polygon(rel: dict):
    outers, inners = [], []
    for m in rel.get("members", []):
        if m.get("type") != "way" or "geometry" not in m:
            continue
        coords = [(p["lon"], p["lat"]) for p in m["geometry"] if p]
        if len(coords) < 2:
            continue
        (inners if m.get("role") == "inner" else outers).append(LineString(coords))
    if not outers:
        return None
    polys = list(polygonize(unary_union(outers)))
    if not polys:
        return None
    geom = unary_union(polys)
    if inners:
        holes = list(polygonize(unary_union(inners)))
        if holes:
            geom = geom.difference(unary_union(holes))
    if not geom.is_valid:
        geom = make_valid(geom)
    if geom.geom_type == "GeometryCollection":
        parts = [g for g in geom.geoms if isinstance(g, (Polygon, MultiPolygon))]
        geom = unary_union(parts) if parts else None
    return geom


ISO_REGION = {
    "UZ-AN": "Andijon", "UZ-BU": "Buxoro", "UZ-FA": "Farg'ona", "UZ-JI": "Jizzax", "UZ-NG": "Namangan",
    "UZ-NW": "Navoiy", "UZ-QA": "Qashqadaryo", "UZ-QR": "Qoraqalpog'iston", "UZ-SA": "Samarqand",
    "UZ-SI": "Sirdaryo", "UZ-SU": "Surxondaryo", "UZ-TK": "Toshkent shahri", "UZ-TO": "Toshkent viloyati",
    "UZ-XO": "Xorazm",
}


def load_boundaries() -> pd.DataFrame:
    # 1) viloyatlar ro'yxati (faqat teglar — kichik so'rov)
    regions = overpass(AREA + 'rel(area.a)["boundary"="administrative"]["admin_level"="4"];out tags;')
    # Qoraqalpog'iston Respublikasi OSM'da admin_level=3
    qr = overpass('[out:json][timeout:120];rel["ISO3166-2"="UZ-QR"]["boundary"="administrative"];out tags;')
    elements: list[dict] = []
    for reg in regions.get("elements", []) + qr.get("elements", []):
        iso = reg.get("tags", {}).get("ISO3166-2", "")
        if not iso.startswith("UZ"):
            continue  # qo'shni davlat viloyatlari
        rid = reg["id"]
        # 2) har viloyat: o'zi va ichidagi tumanlar geometriyasi bilan (bo'lib-bo'lib so'raymiz)
        q = (
            f"[out:json][timeout:600];rel({rid});out geom;"
            f"rel({rid});map_to_area->.r;"
            'rel(area.r)["boundary"="administrative"]["admin_level"="6"];out geom;'
        )
        elements.extend(overpass(q).get("elements", []))
    fetched = _now()
    rows = []
    seen: set[int] = set()
    for el in elements:
        if el["id"] in seen:
            continue
        seen.add(el["id"])
        if el.get("type") != "relation":
            continue
        tags = el.get("tags", {})
        geom = _relation_polygon(el)
        if geom is None or geom.is_empty:
            continue
        level = int(tags.get("admin_level", 0))
        iso = tags.get("ISO3166-2")
        if level == 3 and iso in ISO_REGION:
            level = 4  # Qoraqalpog'iston viloyat darajasida ko'riladi
        rows.append(
            {
                "osm_id": el["id"],
                "admin_level": level,
                "region": ISO_REGION.get(iso) if level == 4 else None,
                "name": tags.get("name"),
                "name_uz": tags.get("name:uz") or tags.get("name:uz-Latn"),
                "name_ru": tags.get("name:ru"),
                "name_en": tags.get("name:en"),
                "iso": tags.get("ISO3166-2"),
                "geom": geom,
                "source": "OpenStreetMap (Overpass API)",
                "license": LICENSE,
                "fetched_at": fetched,
            }
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ nuqtalar

def _points(query: str, kind_fn) -> pd.DataFrame:
    data = overpass(query)
    fetched = _now()
    rows = []
    for el in data.get("elements", []):
        if el["type"] == "node":
            lat, lon = el.get("lat"), el.get("lon")
        else:
            c = el.get("center") or {}
            lat, lon = c.get("lat"), c.get("lon")
        if lat is None or lon is None:
            continue
        tags = el.get("tags", {})
        rows.append(
            {
                "osm_type": el["type"],
                "osm_id": el["id"],
                "lat": lat,
                "lon": lon,
                "kind": kind_fn(tags),
                "name": tags.get("name") or tags.get("name:uz") or tags.get("name:ru"),
                "name_uz": tags.get("name:uz"),
                "name_ru": tags.get("name:ru"),
                "addr_street": tags.get("addr:street"),
                "addr_house": tags.get("addr:housenumber"),
                "opening_hours": tags.get("opening_hours"),
                "tags_json": json.dumps(tags, ensure_ascii=False),
                "source": "OpenStreetMap (Overpass API)",
                "license": LICENSE,
                "fetched_at": fetched,
            }
        )
    return pd.DataFrame(rows)


def load_pharmacies() -> pd.DataFrame:
    q = AREA + 'nwr(area.a)["amenity"="pharmacy"];out center tags;'
    return _points(q, lambda t: "pharmacy")


def _health_kind(t: dict) -> str:
    a = t.get("amenity") or ""
    h = t.get("healthcare") or ""
    if a == "hospital" or h == "hospital":
        return "hospital"
    if a == "clinic" or h in {"clinic", "centre"}:
        return "clinic"
    if a == "doctors" or h == "doctor":
        return "doctors"
    return h or a or "health"


def load_health() -> pd.DataFrame:
    q = (
        AREA
        + '(nwr(area.a)["amenity"~"^(hospital|clinic|doctors)$"];'
        + 'nwr(area.a)["healthcare"~"^(hospital|clinic|centre|doctor)$"];);out center tags;'
    )
    df = _points(q, _health_kind)
    return df.drop_duplicates(subset=["osm_type", "osm_id"]) if len(df) else df


def load_places() -> pd.DataFrame:
    q = (
        AREA
        + 'node(area.a)["place"~"^(city|town|village|hamlet|suburb|neighbourhood|quarter|locality|isolated_dwelling)$"];'
        + "out;"
    )

    def kind(t: dict) -> str:
        return t.get("place", "place")

    return _points(q, kind)


def geom_to_geojson(geom, tolerance: float = 0.0015) -> str:
    g = geom.simplify(tolerance, preserve_topology=True)
    return json.dumps(mapping(g), separators=(",", ":"))


def point(lon: float, lat: float) -> Point:
    return Point(lon, lat)
