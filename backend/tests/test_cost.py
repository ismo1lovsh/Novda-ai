"""5-bosqich: xarajat kalkulyatori — qishloq va shahar ssenariylari farq qiladi, har qator manbali."""
import json

import numpy as np
import pytest
from shapely.geometry import Point, shape

from app.services import cost as cost_mod
from app.services.pdf import render


def _points(store, engine):
    """Urgut tumanidagi qishloq (shifoxonadan uzoq) va Samarqand shahridagi shifoxona yonidagi nuqta."""
    loc = engine.loc
    d = store.df("districts")
    h = store.df("osm_health")
    sam = d[d.district == "Samarqand shahri"].iloc[0]
    g = shape(json.loads(sam.geojson))
    hosp = h[(h.kind == "hospital")]
    hosp = hosp[[g.contains(Point(x, y)) for x, y in zip(hosp.lon, hosp.lat)]]
    city_pt = (float(hosp.iloc[0].lat), float(hosp.iloc[0].lon))
    urg = d[d.district == "Urgut"].iloc[0]
    gu = shape(json.loads(urg.geojson))
    pl = store.df("osm_places")
    vil = pl[pl.kind == "village"]
    vil = vil[[gu.contains(Point(x, y)) for x, y in zip(vil.lon, vil.lat)]]
    # shifoxonalardan eng uzoq qishloq
    best, best_d = None, -1
    for r in vil.head(200).itertuples():
        dist = np.min(np.hypot(h.lat.to_numpy() - r.lat, h.lon.to_numpy() - r.lon))
        if dist > best_d:
            best, best_d = (float(r.lat), float(r.lon)), dist
    return best, city_pt, urg.district_id, sam.district_id


BASE = dict(building="rent", rent_month=6_000_000, area_m2=40, renovation=30_000_000, equipment=25_000_000,
            staff_count=3, salary=4_000_000, groups=["pain", "antibiotic", "cardio"], qty_per_item=20, hours="normal")


def _calc(engine, store, did, pt, lang="uz", **over):
    st = engine.loc.district_stats(did)
    location = {"stats": st, "nearby": engine.loc.nearby(*pt), "assess": engine.loc.assess(st, lang)}
    inp = {**BASE, **over, "district_id": did}
    return cost_mod.calculate(inp, store.df("law_chunks"), engine.drugs.df, lang, location)


def test_rows_tagged_and_official_fees(engine, store):
    village, city, urg, sam = _points(store, engine)
    r = _calc(engine, store, urg, village)
    tags = {x["key"]: x["tag"] for x in r["initial"] + r["monthly"]}
    assert tags["fee_app"] == "official" and tags["fee_duty"] == "official"
    assert tags["rent"] == "user" and tags["salary"] == "user" and tags["stock"] == "mixed"
    fee = {x["key"]: x["amount"] for x in r["initial"]}
    assert fee["fee_app"] == 880000 and fee["fee_duty"] == 4400000
    for x in r["initial"] + r["monthly"]:
        if x["tag"] in ("official", "mixed"):
            assert x["source"], x["key"]
    # kommunal kiritilmagan — o'zimizdan to'ldirilmaydi
    assert any("ommunal" in m for m in r["missing"])


def test_village_vs_city_differ(engine, store):
    village, city, urg, sam = _points(store, engine)
    rv = _calc(engine, store, urg, village)
    rc = _calc(engine, store, sam, city)
    sv, sc = rv["location"]["stats"], rc["location"]["stats"]
    assert sv["kind"] == "tuman" and sc["kind"] == "shahar"
    assert sv["pharmacies_per_10k"] < sc["pharmacies_per_10k"]
    nv, nc = rv["location"]["nearby"], rc["location"]["nearby"]
    hv = nv["health"]["1000"]["hospital"] + nv["health"]["1000"]["clinic"]
    hc = nc["health"]["1000"]["hospital"] + nc["health"]["1000"]["clinic"]
    assert hc > hv
    assert rv["references"][0]["amount"] != rc["references"][0]["amount"]  # o'rtacha ish haqi farqi (siat)


def test_area_warning(engine, store):
    village, city, urg, sam = _points(store, engine)
    r = _calc(engine, store, urg, village, area_m2=20)
    assert any("34" in w["text"] for w in r["warnings"])


def test_pdf_renders(engine, store):
    village, city, urg, sam = _points(store, engine)
    r = _calc(engine, store, sam, city)
    pdf = render(r, "uz")
    assert pdf[:4] == b"%PDF" and len(pdf) > 5000
    pdf_ru = render(_calc(engine, store, sam, city, lang="ru"), "ru")
    assert pdf_ru[:4] == b"%PDF"
