"""Statistika agentligi (siat.stat.uz) ochiq ma'lumotlari, CC BY 4.0.

API: https://api.siat.stat.uz/sdmx/{id}/table/download/?download_format=csv
  -> JSON {"file": "<csv manzili>", "updated_at": ...} qaytaradi, CSV o'sha manzildan olinadi.
CSV tuzilishi: Code, Klassifikator(uz), _ru, _en, _uzc, keyin yillar ustunlari.
Viloyat qatoridan keyin uning tumanlari keladi. 0.0 = ma'lumot yo'q (NULL qilamiz).
"""
from __future__ import annotations

import io
import json
import time

import pandas as pd

from app.textnorm import clean_display, place_key, region_key
from etl.http import fetch, fetch_json

API = "https://api.siat.stat.uz/sdmx"
LICENSE = "CC BY 4.0"

# id -> (qisqa kod, birlik uz, birlik ru)
INDICATORS: dict[int, tuple[str, str, str]] = {
    246: ("population", "ming kishi", "тыс. человек"),
    500: ("avg_wage", "so'm", "сум"),
    1418: ("hospitals", "birlik", "единиц"),
    1362: ("polyclinics", "birlik", "единиц"),
    3193: ("doctors_per_10k", "10 000 aholiga", "на 10 000 населения"),
    3194: ("beds_per_10k", "10 000 aholiga", "на 10 000 населения"),
    2846: ("doctors", "kishi", "человек"),
    1385: ("ari_cases", "holat", "случаев"),
}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def fetch_indicator(ind_id: int) -> tuple[dict, pd.DataFrame]:
    meta = fetch_json(f"{API}/{ind_id}/", "siat")
    link = fetch_json(f"{API}/{ind_id}/table/download/?download_format=csv", "siat")
    csv_bytes = fetch(link["file"].split("?")[0], "siat", suffix=".csv")
    text = csv_bytes.decode("utf-8-sig")
    df = pd.read_csv(io.StringIO(text), dtype=str)
    return {"meta": meta, "link": link}, df


def parse_indicator(ind_id: int, info: dict, df: pd.DataFrame) -> pd.DataFrame:
    code, unit_uz, unit_ru = INDICATORS[ind_id]
    meta = info["meta"]
    fetched = _now()
    year_cols = [c for c in df.columns if str(c).strip().isdigit()]
    rows = []
    current_region = None
    for _, r in df.iterrows():
        soato = str(r["Code"]).strip()
        name_uz = clean_display(r.get("Klassifikator"))
        name_ru = clean_display(r.get("Klassifikator_ru"))
        if len(soato) <= 4:
            level = "country" if soato == "1700" else "region"
            if level == "region":
                current_region = region_key(name_uz)
            region = current_region if level == "region" else None
        else:
            level = "district"
            region = current_region
        for y in year_cols:
            raw = r.get(y)
            try:
                val = float(str(raw).replace(" ", "").replace(",", "."))
            except (TypeError, ValueError):
                val = None
            if val is not None and val == 0.0:
                val = None  # 0.0 = ma'lumot yo'q
            rows.append(
                {
                    "indicator_id": ind_id,
                    "indicator": code,
                    "indicator_name_uz": clean_display(meta.get("name_uz") or meta.get("name")),
                    "indicator_name_ru": clean_display(meta.get("name_ru")),
                    "unit_uz": unit_uz,
                    "unit_ru": unit_ru,
                    "soato": soato,
                    "level": level,
                    "region": region,
                    "name_uz": name_uz,
                    "name_ru": name_ru,
                    "district_key": place_key(name_uz) if level == "district" else None,
                    "year": int(y),
                    "value": val,
                    "source": f"siat.stat.uz #{ind_id} ({meta.get('code')})",
                    "source_url": f"https://siat.stat.uz/reports-filed/{ind_id}/table",
                    "license": LICENSE,
                    "updated_at": info["link"].get("updated_at"),
                    "fetched_at": fetched,
                }
            )
    return pd.DataFrame(rows)


def load_all() -> tuple[pd.DataFrame, list[dict]]:
    frames = []
    report = []
    for ind_id in INDICATORS:
        try:
            info, df = fetch_indicator(ind_id)
            parsed = parse_indicator(ind_id, info, df)
            frames.append(parsed)
            report.append(
                {
                    "id": ind_id,
                    "code": INDICATORS[ind_id][0],
                    "name": info["meta"].get("name_uz") or info["meta"].get("name"),
                    "rows": int(parsed["value"].notna().sum()),
                    "districts": int(parsed.loc[parsed.level == "district", "soato"].nunique()),
                    "years": f"{parsed.year.min()}-{parsed.year.max()}",
                    "ok": True,
                }
            )
        except Exception as exc:  # noqa: BLE001
            report.append({"id": ind_id, "code": INDICATORS[ind_id][0], "ok": False, "error": str(exc)[:200]})
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return out, report


if __name__ == "__main__":
    data, rep = load_all()
    print(json.dumps(rep, ensure_ascii=False, indent=1))
