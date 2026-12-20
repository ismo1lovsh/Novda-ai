"""Barcha manbalarni yig'ib, bitta DuckDB bazasini quradi: data/novda.duckdb

  python -m etl.build_all            # internet bo'lsa yangi manbalarni ham yuklaydi (kesh bo'lsa — keshdan)
  DATA_MODE=offline python -m etl.build_all   # faqat data/raw/ keshidan

Har bir jadvalda `source` va `fetched_at` ustunlari bor; `meta_tables` jadvalida umumiy ro'yxat.
Baza avval vaqtinchalik faylga yoziladi, keyin almashtiriladi (ishlab turgan server buzilmaydi).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

from app.config import settings
from etl import districts as dmod
from etl import excel, geocode, lex, osm, siat
from etl.osm import geom_to_geojson


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _say(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def build(db_path: Path | None = None, with_lex: bool = True) -> dict:
    db_path = Path(db_path or settings.db_path)
    tmp = db_path.with_suffix(".building.duckdb")
    if tmp.exists():
        tmp.unlink()
    built_at = _now()
    report: dict = {"built_at": built_at, "data_mode": settings.data_mode, "tables": {}}
    tables: dict[str, pd.DataFrame] = {}
    meta: list[dict] = []

    def add(name: str, df: pd.DataFrame, source: str, note: str = "") -> None:
        tables[name] = df
        fetched = None
        if "fetched_at" in df.columns and len(df):
            fetched = str(df["fetched_at"].dropna().max()) if df["fetched_at"].notna().any() else None
        meta.append({"table_name": name, "rows": int(len(df)), "source": source, "fetched_at": fetched,
                     "built_at": built_at, "note": note})
        _say(f"{name}: {len(df)} qator")

    # 1) Excel
    src = excel.discover()
    ph, stats = excel.load_pharmacies(src.pharmacies)
    prices = excel.load_prices(src.prices)
    report["excel"] = {"pharmacies_file": src.pharmacies.name, "prices_file": src.prices.name,
                       "zip": str(src.zip_path) if src.zip_path else None,
                       "others": [p.name for p in src.others]}

    # 2) siat
    sv, siat_rep = siat.load_all()
    report["siat"] = siat_rep
    add("siat_indicators", sv, "siat.stat.uz SDMX API (CC BY 4.0)")

    # 3) OSM
    bnd = osm.load_boundaries()
    places = osm.load_places()
    osm_ph = osm.load_pharmacies()
    health = osm.load_health()

    # 4) Tumanlar
    dist = dmod.match_districts(ph, sv, bnd, places)
    nb = dmod.neighbors(dist)
    add("districts", dist, "Excel + siat.stat.uz + OpenStreetMap")
    add("district_neighbors", nb, "OpenStreetMap chegaralari asosida hisoblangan")

    regs = bnd[bnd.admin_level == 4].copy()
    regs["geojson"] = regs.geom.apply(lambda g: geom_to_geojson(g, 0.005))
    regs = regs.drop(columns=["geom"])
    add("regions_geo", regs, "OpenStreetMap (ODbL)")

    # 5) Dorixonalar + geokodlash natijalari (bo'lsa)
    geo = geocode.load_results()
    ph = ph.copy()
    ph["id"] = ph["id"].astype(str)
    if len(geo):
        geo = geo.rename(columns={"pharmacy_id": "id", "method": "geo_method", "matched": "geo_matched",
                                  "updated_at": "geo_updated_at"})
        ph = ph.merge(geo, on="id", how="left")
    else:
        for c in ["lat", "lon", "precision", "geo_method", "geo_matched", "geo_updated_at"]:
            ph[c] = None
    # geokod bo'lmasa — tuman markazi
    centers = dist.set_index(["region", "district_key"])[["center_lat", "center_lon"]]
    miss = ph.lat.isna()
    if miss.any():
        idx = list(zip(ph.loc[miss, "region"], ph.loc[miss, "district_key"]))
        ph.loc[miss, "lat"] = [centers.center_lat.get(k) for k in idx]
        ph.loc[miss, "lon"] = [centers.center_lon.get(k) for k in idx]
        ph.loc[miss, "precision"] = "tuman"
        ph.loc[miss, "geo_method"] = "district_center"
    add("pharmacies", ph, "Ozbekiston_dorixonalari.xlsx (Statistika agentligi, Open Data Challenge)")
    add("pharmacy_region_stats", stats, "Ozbekiston_dorixonalari.xlsx — viloyatlar bo'yicha jami varag'i")
    add("prices", prices, "referent-prices.xlsx (referent narxlar)")
    add("osm_pharmacies", osm_ph, "OpenStreetMap (ODbL), Overpass API")
    add("osm_health", health, "OpenStreetMap (ODbL), Overpass API")
    add("osm_places", places, "OpenStreetMap (ODbL), Overpass API")

    # 6) Qonunlar
    if with_lex:
        docs, chunks, lex_rep = lex.build()
        report["lex"] = [{k: v for k, v in r.items() if k != "log"} for r in lex_rep]
        add("law_docs", pd.DataFrame(docs), "lex.uz (Milliy huquqiy axborot bazasi)")
        add("law_chunks", pd.DataFrame(chunks), "lex.uz (Milliy huquqiy axborot bazasi)")

    # 7) Yozish
    con = duckdb.connect(str(tmp))
    for name, df in tables.items():
        df = df.copy()
        for c in df.columns:
            if df[c].dtype == object:
                df[c] = df[c].map(lambda v: v if v is None or isinstance(v, (str, int, float, bool)) else
                                  json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v))
        con.register("df_tmp", df)
        con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM df_tmp')
        con.unregister("df_tmp")
    mdf = pd.DataFrame(meta)
    con.register("m", mdf)
    con.execute("CREATE TABLE meta_tables AS SELECT * FROM m")
    con.unregister("m")
    con.execute("CREATE TABLE build_report AS SELECT ? AS built_at, ? AS report_json",
                [built_at, json.dumps(report, ensure_ascii=False, default=str)])
    con.close()
    if db_path.exists():
        db_path.unlink()
    os.replace(tmp, db_path)
    report["tables"] = {m["table_name"]: m["rows"] for m in meta}
    _say(f"tayyor: {db_path}")
    return report


if __name__ == "__main__":
    out = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--out=")), None)
    rep = build(db_path=Path(out) if out else None, with_lex="--no-lex" not in sys.argv)
    print(json.dumps(rep["tables"], ensure_ascii=False, indent=1))
