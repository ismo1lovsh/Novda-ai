"""Excel manbalarini o'qish: dorixonalar ro'yxati va referent narxlar.

Manba qidiruv tartibi:
  1) loyiha ildizidagi novda_data.zip (ichidagi .xlsx fayllar data/raw/excel/ ga ochiladi)
  2) loyiha ildizidagi yoki data/raw/excel/ dagi .xlsx fayllar
Fayl turi ustun nomlari bo'yicha aniqlanadi (fayl nomiga bog'lanmaymiz).
"""
from __future__ import annotations

import re
import shutil
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from app.config import ROOT_DIR, settings
from app.textnorm import (
    clean_display,
    parse_number,
    pharmacy_name_key,
    place_key,
    pretty_pharmacy_name,
    region_key,
    translit_key,
)

EXCEL_DIR = settings.raw_dir / "excel"

CURRENCY_CODES = {
    "доллар сша": "USD",
    "узбекский сум": "UZS",
    "евро": "EUR",
    "российский рубль": "RUB",
}


@dataclass
class SourceFiles:
    pharmacies: Path | None
    prices: Path | None
    others: list[Path]
    zip_path: Path | None
    zip_members: list[str]


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def discover() -> SourceFiles:
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = ROOT_DIR / "novda_data.zip"
    members: list[str] = []
    if zip_path.exists():
        with zipfile.ZipFile(zip_path) as zf:
            members = zf.namelist()
            for m in members:
                if m.endswith("/"):
                    continue
                target = EXCEL_DIR / Path(m).name
                # zip slip himoyasi: faqat fayl nomi olinadi
                with zf.open(m) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    else:
        for f in ROOT_DIR.glob("*.xlsx"):
            target = EXCEL_DIR / f.name
            if not target.exists() or target.stat().st_mtime < f.stat().st_mtime:
                shutil.copy2(f, target)

    pharm = prices = None
    others: list[Path] = []
    for f in sorted(EXCEL_DIR.iterdir()):
        if f.suffix.lower() not in {".xlsx", ".xls", ".xlsm"}:
            if f.is_file():
                others.append(f)
            continue
        try:
            sheets = pd.ExcelFile(f).sheet_names
        except Exception:  # noqa: BLE001
            others.append(f)
            continue
        if "Dorixonalar" in sheets:
            pharm = f
        elif "Referent narxlar" in sheets or any("референт" in s.lower() for s in sheets):
            prices = f
        else:
            others.append(f)
    return SourceFiles(pharm, prices, others, zip_path if zip_path.exists() else None, members)


# ------------------------------------------------------------------ manzil

_STREET_RE = re.compile(
    r"(ko'chasi|kochasi|kuchasi|ko'cha|shoh ko'chasi|tor ko'chasi|berk ko'chasi|ko'ch\.|"
    r"massivi|massiv|mavzesi|mavze|kvartal|daha|guzar|maydoni|shoxko'chasi|prospekti|shoxkochasi|"
    r"qishlog'i|qishlogi|ovul|ovuli|posyolka|shaharchasi|"
    r"ул\.|улица|проспект|кўчаси|массив)",
    re.I,
)
_MFY_RE = re.compile(r"\b(mfy|m\.f\.y|mahalla|mahallasi|ssg|qfy|мфй)\b", re.I)
_HOUSE_RE = re.compile(r"(\d+[\w/\-]*)\s*-?\s*(uy|уй|дом|bino|ҳонадон)?", re.I)
_SKIP_RE = re.compile(r"\b(viloyati|viloyat|tumani|tuman|shahri|respublikasi|o'zbekiston)\b", re.I)


def parse_address(addr: str) -> dict:
    """ "Islomobod MFY, Toshkent ko'chasi, 53-uy" -> {mfy, street, house} """
    a = clean_display(addr)
    parts = [p.strip() for p in re.split(r"[,;]", a) if p.strip()]
    mfy = street = house = None
    for p in parts:
        pl = p.lower()
        if _MFY_RE.search(pl) and not mfy:
            mfy = re.sub(r"\s*\b(MFY|mfy|M\.F\.Y|mahallasi|mahalla|SSG|QFY)\b\.?", "", p).strip(" -")
            # "Pomuza MFY 21 asr ko'chasi" kabi bitta bo'lakdagi ko'cha
            rest = re.split(r"\bMFY\b", p, flags=re.I)
            if len(rest) > 1 and _STREET_RE.search(rest[1]) and not street:
                street = rest[1].strip()
                mfy = rest[0].strip()
            continue
        if _STREET_RE.search(pl) and not street:
            street = p
            continue
        if re.search(r"\d", p) and re.search(r"(uy|уй|xonadon|bino|дом|^\d)", pl) and not house:
            m = re.search(r"(\d+(?:[/\-]\d+)?(?:[/\-]?[a-zа-я](?![a-zа-я]))?)", p, re.I)
            if m and "xonadon" not in pl:
                house = m.group(1).rstrip("-/")
            continue
        if _SKIP_RE.search(pl):
            continue
    if street:
        street = re.sub(r"\s+", " ", street)
    return {"mfy": mfy or None, "street": street or None, "house": house or None}


# ------------------------------------------------------------------ dorixonalar

def load_pharmacies(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    fetched = _now()
    df = pd.read_excel(path, sheet_name="Dorixonalar", dtype=str)
    expected = ["#", "Viloyat", "Tuman/Shahar", "Dorixona nomi", "Manzil"]
    missing = [c for c in expected if c not in df.columns]
    if missing:
        raise ValueError(f"Dorixonalar varag'ida ustunlar yo'q: {missing}")
    rows = []
    for i, r in df.iterrows():
        region = region_key(r["Viloyat"])
        district = clean_display(r["Tuman/Shahar"])
        addr = clean_display(r["Manzil"])
        parsed = parse_address(addr)
        rows.append(
            {
                "id": int(float(r["#"])),
                "region": region,
                "district": district,
                "district_key": place_key(district),
                "name": clean_display(r["Dorixona nomi"]),
                "name_display": pretty_pharmacy_name(r["Dorixona nomi"]),
                "name_key": pharmacy_name_key(r["Dorixona nomi"]),
                "address": addr,
                "mfy": parsed["mfy"],
                "street": parsed["street"],
                "house": parsed["house"],
                "source": path.name,
                "source_sheet": "Dorixonalar",
                "source_row": int(i) + 2,  # Excel qator raqami (sarlavha 1-qator)
                "fetched_at": fetched,
            }
        )
    ph = pd.DataFrame(rows)

    st = pd.read_excel(path, sheet_name="Statistika", dtype=str)
    st.columns = [c.strip() for c in st.columns]
    stat_rows = []
    for i, r in st.iterrows():
        name = clean_display(r.iloc[0])
        val = parse_number(r.iloc[1])
        if not name or val is None:
            continue
        stat_rows.append(
            {
                "region": "JAMI" if name.upper() == "JAMI" else region_key(name),
                "pharmacies_count": int(val),
                "source": path.name,
                "source_sheet": "Statistika",
                "source_row": int(i) + 2,
                "fetched_at": fetched,
            }
        )
    return ph, pd.DataFrame(stat_rows)


# ------------------------------------------------------------------ narxlar

_FORM_WORDS = [
    ("таблетки", "tabletka"), ("таблетка", "tabletka"), ("капсулы", "kapsula"), ("капсула", "kapsula"),
    ("раствор", "eritma"), ("порошок", "kukun"), ("лиофилизат", "liofilizat"), ("сироп", "sirop"),
    ("суспензия", "suspenziya"), ("мазь", "malham"), ("крем", "krem"), ("гель", "gel"),
    ("капли", "tomchi"), ("спрей", "sprey"), ("суппозитории", "sham"), ("аэрозоль", "aerozol"),
    ("гранулы", "granula"), ("концентрат", "konsentrat"), ("эмульсия", "emulsiya"),
    ("пластырь", "plastir"), ("драже", "draje"), ("настойка", "nastoyka"),
]


def dosage_form(package: str) -> str | None:
    low = (package or "").lower()
    for ru, uz in _FORM_WORDS:
        if ru in low:
            return uz
    return None


def load_prices(path: Path) -> pd.DataFrame:
    fetched = _now()
    xl = pd.ExcelFile(path)
    sheet = "Referent narxlar" if "Referent narxlar" in xl.sheet_names else xl.sheet_names[0]
    df = pd.read_excel(path, sheet_name=sheet, dtype=str)
    cols = list(df.columns)

    def col(prefix: str) -> str:
        for c in cols:
            if c.strip().lower().startswith(prefix.lower()):
                return c
        raise ValueError(f"ustun topilmadi: {prefix}; bor ustunlar: {cols}")

    c_id, c_trade, c_mnn = col("Pharm ID"), col("Торговая марка"), col("МНН")
    c_man, c_pack, c_reg = col("Производитель"), col("Упаковка"), col("Номер регистрации")
    c_cur, c_ceil = col("Валюта"), col("Предельная цена")
    c_whole, c_retail, c_pid = col("Оптовая цена"), col("Розничная цена"), col("ИД упаковки")

    rows = []
    for i, r in df.iterrows():
        cur_label = clean_display(r[c_cur])
        code = CURRENCY_CODES.get(cur_label.lower(), cur_label.upper()[:3] if cur_label else None)
        trade = clean_display(r[c_trade])
        mnn = clean_display(r[c_mnn])
        pack = clean_display(r[c_pack])
        pid = parse_number(r[c_id])
        pkg = parse_number(r[c_pid])
        rows.append(
            {
                "row_id": int(i) + 2,
                "pharm_id": int(pid) if pid is not None else None,
                "trade_name": trade,
                "mnn": mnn,
                "manufacturer": clean_display(r[c_man]),
                "package": pack,
                "dosage_form": dosage_form(pack),
                "reg_number": clean_display(r[c_reg]),
                "currency": code,
                "currency_label": cur_label,
                "ceiling_price": parse_number(r[c_ceil]),
                "wholesale_uzs": parse_number(r[c_whole]),
                "retail_uzs": parse_number(r[c_retail]),
                "package_id": int(pkg) if pkg is not None else None,
                "trade_key": translit_key(trade),
                "mnn_key": translit_key(mnn),
                "source": path.name,
                "source_sheet": sheet,
                "source_row": int(i) + 2,
                "fetched_at": fetched,
            }
        )
    return pd.DataFrame(rows)
