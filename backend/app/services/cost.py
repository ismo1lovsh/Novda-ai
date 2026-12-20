"""Dorixona ochish xarajatlari kalkulyatori.

Qoida: har bir qator yoki "rasmiy manba" (lex.uz, referent narxlar, siat.stat.uz), yoki "siz kiritdingiz".
Manbasi yo'q qator hech qachon o'zimizdan to'ldirilmaydi — u "kiritilmagan" ro'yxatiga tushadi.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from app.textnorm import translit_key

# Boshlang'ich assortiment guruhlari: aniq MNN ro'yxatlari (referent narxlar faylida bor nomlar)
GROUPS: dict[str, dict] = {
    "pain": {"uz": "Og'riq qoldiruvchi va isitma tushiruvchi", "ru": "Обезболивающие и жаропонижающие",
             "mnn": ["парацетамол", "ибупрофен", "метамизол натрия", "диклофенак", "кеторолак", "нимесулид"]},
    "antibiotic": {"uz": "Antibiotiklar", "ru": "Антибиотики",
                   "mnn": ["амоксициллин", "амоксициллин + клавулановая кислота", "азитромицин", "цефтриаксон",
                           "ципрофлоксацин", "цефазолин"]},
    "cardio": {"uz": "Yurak-qon tomir", "ru": "Сердечно-сосудистые",
               "mnn": ["амлодипин", "эналаприл", "лизиноприл", "бисопролол", "лозартан", "аторвастатин"]},
    "diabetes": {"uz": "Qandli diabet", "ru": "Сахарный диабет", "mnn": ["метформин", "гликлазид", "глимепирид"]},
    "respiratory": {"uz": "Yo'tal va nafas yo'llari", "ru": "Кашель и дыхательные пути",
                    "mnn": ["амброксол", "ацетилцистеин"]},
    "gastro": {"uz": "Oshqozon-ichak", "ru": "Желудочно-кишечные", "mnn": ["омепразол", "пантопразол", "дротаверин"]},
    "allergy": {"uz": "Allergiyaga qarshi", "ru": "Противоаллергические",
                "mnn": ["лоратадин", "цетиризин", "хлоропирамин", "дезлоратадин"]},
    "vitamins": {"uz": "Vitaminlar", "ru": "Витамины",
                 "mnn": ["аскорбиновая кислота", "цианокобаламин", "колекальциферол", "фолиевая кислота"]},
    "solutions": {"uz": "Infuziya eritmalari", "ru": "Инфузионные растворы",
                  "mnn": ["натрия хлорид", "декстроза", "калия хлорид"]},
}

L = {
    "uz": {
        "fee_app": "Litsenziya arizasini ko'rib chiqish yig'imi",
        "fee_duty": "Litsenziya uchun davlat boji",
        "buy": "Bino sotib olish", "renovation": "Ta'mirlash", "equipment": "Jihozlar va mebel",
        "stock": "Boshlang'ich dori zaxirasi (ulgurji narxda)",
        "rent": "Ijara", "salary": "Xodimlar ish haqi", "utilities": "Kommunal to'lovlar",
        "avg_wage": "Hududdagi o'rtacha oylik ish haqi (ma'lumot uchun)",
        "official": "rasmiy manba", "user": "siz kiritdingiz", "mixed": "rasmiy narx × siz kiritgan miqdor",
        "area_warn": "Kiritilgan maydon ({area} m²) litsenziya talabidagi jami maydondan ({min} m²) kam.",
        "staff_note": "Shtatda kamida bir xodim oliy farmatsevtik ma'lumotli bo'lishi talab qilinadi.",
        "h24_note": "24/7 rejimda smenalar ko'payadi — xodimlar sonini shunga qarab kiriting.",
        "not_entered": "kiritilmagan",
    },
    "ru": {
        "fee_app": "Сбор за рассмотрение заявления на лицензию",
        "fee_duty": "Государственная пошлина за лицензию",
        "buy": "Покупка помещения", "renovation": "Ремонт", "equipment": "Оборудование и мебель",
        "stock": "Стартовый запас лекарств (по оптовой цене)",
        "rent": "Аренда", "salary": "Зарплата сотрудников", "utilities": "Коммунальные платежи",
        "avg_wage": "Средняя зарплата в районе (для справки)",
        "official": "официальный источник", "user": "вы ввели", "mixed": "офиц. цена × ваше количество",
        "area_warn": "Указанная площадь ({area} м²) меньше общей площади по лицензионным требованиям ({min} м²).",
        "staff_note": "В штате должен быть минимум один сотрудник с высшим фармацевтическим образованием.",
        "h24_note": "В режиме 24/7 больше смен — укажите число сотрудников с учётом этого.",
        "not_entered": "не указано",
    },
}


@dataclass
class OfficialValues:
    bhm: float | None
    bhm_source: dict | None
    app_fee_mult: float | None
    app_fee_source: dict | None
    duty_mult: float | None
    duty_source: dict | None
    min_area: float | None
    min_area_branch: float | None
    area_source: dict | None
    staff_source: dict | None


def _src_from_chunk(c: dict) -> dict:
    return {"type": "lex", "title": c["doc_title"], "number": c.get("doc_number"), "date": c.get("doc_date"),
            "article": c["article"], "url": c["url"], "updated": c.get("fetched_at"),
            "quote": c["text"][:600]}


def official_values(chunks: pd.DataFrame) -> OfficialValues:
    """Rasmiy qiymatlarni bazadagi qonun matnidan o'qiydi (qo'lda yozilgan raqam yo'q)."""
    def chunk(doc_key, article=None, contains=None, lang="uz"):
        sub = chunks[(chunks.doc_key == doc_key) & (chunks.lang == lang)]
        if article:
            sub = sub[sub.article == article]
        if contains:
            sub = sub[sub.text.str.contains(contains, case=False, regex=True)]
        return sub.iloc[0].to_dict() if len(sub) else None

    bhm = bhm_src = None
    c = chunk("bhm_2026", contains="bazaviy hisoblash miqdori")
    if c:
        m = re.search(r"bazaviy hisoblash miqdori\s*[—–-]\s*([\d\s]+)\s*so.m", c["text"])
        if m:
            bhm = float(re.sub(r"\s", "", m.group(1)))
            bhm_src = _src_from_chunk(c)
    app = app_src = duty = duty_src = None
    c = chunk("licensing_unified", "29-ilova, 6-band", "yig.im miqdori")
    if c:
        m = re.search(r"bazaviy hisoblash miqdorining\s+(\d+)\s+baravari", c["text"])
        if m:
            app, app_src = float(m.group(1)), _src_from_chunk(c)
    c = chunk("licensing_unified", "29-ilova, 7-band", "davlat boji")
    if c:
        m = re.search(r"bazaviy hisoblash miqdorining\s+(\d+)\s+baravari", c["text"])
        if m:
            duty, duty_src = float(m.group(1)), _src_from_chunk(c)
    area = area_b = area_src = None
    c = chunk("licensing_unified", "29-ilova, 9-band", r"Jami\s+\d+\s*/\s*\d+")
    if c:
        m = re.search(r"Jami\s+(\d+)\s*/\s*(\d+)", c["text"])
        if m:
            area, area_b = float(m.group(1)), float(m.group(2))
            s = _src_from_chunk(c)
            i = c["text"].find("Tashrif buyuruvchilarga")
            s["quote"] = c["text"][max(0, i):i + 600] if i >= 0 else s["quote"]
            area_src = s
    staff_src = None
    c = chunk("licensing_unified", "29-ilova, 9-band", "kamida bir xodim")
    if c:
        staff_src = _src_from_chunk(c)
        i = c["text"].find("kamida bir xodim")
        staff_src["quote"] = c["text"][max(0, i - 40): i + 400]
    return OfficialValues(bhm, bhm_src, app, app_src, duty, duty_src, area, area_b, area_src, staff_src)


def group_prices(prices: pd.DataFrame, group_ids: list[str], lang: str = "uz") -> list[dict]:
    """Har bir MNN uchun: referent ro'yxatidagi qadoqlar soni va ulgurji narx medianasi (so'm)."""
    if "mnn_full_key" not in prices.columns:
        prices = prices.assign(mnn_full_key=prices["mnn"].fillna("").map(translit_key))
    out = []
    for gid in group_ids:
        g = GROUPS.get(gid)
        if not g:
            continue
        for mnn in g["mnn"]:
            k = translit_key(mnn)
            rows = prices[(prices.mnn_full_key == k) & prices.wholesale_uzs.notna()]
            if not len(rows):
                continue
            med = float(rows.wholesale_uzs.median())
            out.append({
                "group": gid, "group_name": g[lang], "mnn": mnn, "packages": int(len(rows)),
                "median_wholesale_uzs": round(med, 2),
                "min_wholesale_uzs": round(float(rows.wholesale_uzs.min()), 2),
                "max_wholesale_uzs": round(float(rows.wholesale_uzs.max()), 2),
                "source_rows": rows.source_row.astype(int).head(50).tolist(),
                "source_file": rows.iloc[0]["source"],
                "updated": rows.iloc[0]["fetched_at"],
            })
    return out


def _num(v) -> float | None:
    try:
        if v is None or v == "":
            return None
        f = float(v)
        return f if f >= 0 else None
    except (TypeError, ValueError):
        return None


def calculate(inp: dict, chunks: pd.DataFrame, prices: pd.DataFrame, lang: str = "uz",
              location: dict | None = None) -> dict:
    t = L["ru" if lang == "ru" else "uz"]
    ov = official_values(chunks)
    initial, monthly, refs, missing, warnings = [], [], [], [], []

    def row(lst, key, label, amount, tag, source=None, note=None, detail=None):
        lst.append({"key": key, "label": label, "amount": round(amount, 2) if amount is not None else None,
                    "tag": tag, "tag_label": t[tag], "source": source, "note": note, "detail": detail})

    # --- rasmiy: litsenziya yig'imi va davlat boji (BHM asosida)
    if ov.bhm and ov.app_fee_mult:
        row(initial, "fee_app", t["fee_app"], ov.app_fee_mult * ov.bhm, "official",
            [ov.app_fee_source, ov.bhm_source],
            f"{int(ov.app_fee_mult)} × BHM ({int(ov.bhm):,} so'm)".replace(",", " "))
    else:
        missing.append(t["fee_app"])
    if ov.bhm and ov.duty_mult:
        row(initial, "fee_duty", t["fee_duty"], ov.duty_mult * ov.bhm, "official",
            [ov.duty_source, ov.bhm_source],
            f"{int(ov.duty_mult)} × BHM ({int(ov.bhm):,} so'm)".replace(",", " "))
    else:
        missing.append(t["fee_duty"])

    # --- bino
    building = inp.get("building")
    area = _num(inp.get("area_m2"))
    if building == "buy":
        v = _num(inp.get("buy_price"))
        if v is not None:
            row(initial, "buy", t["buy"], v, "user")
        else:
            missing.append(t["buy"])
    if building == "rent":
        v = _num(inp.get("rent_month"))
        if v is None and _num(inp.get("rent_per_m2")) is not None and area:
            v = _num(inp.get("rent_per_m2")) * area
        if v is not None:
            row(monthly, "rent", t["rent"], v, "user")
        else:
            missing.append(t["rent"])
    if area is not None and ov.min_area and area < ov.min_area:
        warnings.append({"text": t["area_warn"].format(area=int(area), min=int(ov.min_area)), "source": ov.area_source})

    for key in ("renovation", "equipment"):
        v = _num(inp.get(key))
        if v is not None:
            row(initial, key, t[key], v, "user")
        else:
            missing.append(t[key])

    # --- boshlang'ich zaxira: rasmiy ulgurji narx (median) × foydalanuvchi kiritgan qadoq soni
    groups = inp.get("groups") or []
    qty = _num(inp.get("qty_per_item"))
    stock_detail = []
    if groups and qty:
        gp = group_prices(prices, groups, lang)
        total = 0.0
        for g in gp:
            s = g["median_wholesale_uzs"] * qty
            g["qty"] = int(qty)
            g["sum_uzs"] = round(s, 2)
            total += s
            stock_detail.append(g)
        if stock_detail:
            src = {"type": "excel", "title": "referent-prices.xlsx", "detail": f"{sum(g['packages'] for g in gp)} qator",
                   "updated": gp[0]["updated"]}
            row(initial, "stock", t["stock"], total, "mixed", [src],
                f"{len(stock_detail)} MNN × {int(qty)} qadoq", stock_detail)
    else:
        missing.append(t["stock"])

    # --- xodimlar
    staff = _num(inp.get("staff_count"))
    salary = _num(inp.get("salary"))
    if staff and salary:
        row(monthly, "salary", t["salary"], staff * salary, "user", note=f"{int(staff)} × {int(salary):,}".replace(",", " "))
    else:
        missing.append(t["salary"])
    if ov.staff_source:
        warnings.append({"text": t["staff_note"], "source": ov.staff_source, "level": "info"})
    if inp.get("hours") == "24/7":
        warnings.append({"text": t["h24_note"], "level": "info"})

    v = _num(inp.get("utilities"))
    if v is not None:
        row(monthly, "utilities", t["utilities"], v, "user")
    else:
        missing.append(t["utilities"])

    # --- ma'lumot uchun: o'rtacha ish haqi (siat)
    if location and location.get("stats") and location["stats"].get("avg_wage"):
        st = location["stats"]
        refs.append({"key": "avg_wage", "label": t["avg_wage"], "amount": round(float(st["avg_wage"]), 2),
                     "year": st.get("avg_wage_year"), "tag": "official", "tag_label": t["official"],
                     "source": {"type": "siat", "title": "siat.stat.uz #500", "detail": f"{st['district']}, {st.get('avg_wage_year')}",
                                "url": "https://siat.stat.uz/reports-filed/500/table"}})

    tot_i = sum(r["amount"] for r in initial if r["amount"] is not None)
    tot_m = sum(r["amount"] for r in monthly if r["amount"] is not None)
    official_i = sum(r["amount"] for r in initial if r["tag"] == "official")
    return {
        "type": "cost",
        "lang": lang,
        "initial": initial, "monthly": monthly, "references": refs,
        "totals": {"initial": round(tot_i, 2), "monthly": round(tot_m, 2), "initial_official": round(official_i, 2)},
        "missing": missing, "warnings": warnings,
        "official": {"bhm": ov.bhm, "min_area_m2": ov.min_area, "min_area_branch_m2": ov.min_area_branch},
        "location": location,
        "inputs": {k: inp.get(k) for k in ("region", "district_id", "address", "building", "area_m2", "hours",
                                          "staff_count", "groups", "qty_per_item")},
    }


def groups_catalog(lang: str = "uz") -> list[dict]:
    return [{"id": k, "name": v["uz" if lang != "ru" else "ru"], "mnn": v["mnn"]} for k, v in GROUPS.items()]
