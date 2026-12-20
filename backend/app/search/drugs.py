"""Dori narxlari bo'yicha qidiruv: savdo nomi yoki MNN (xalqaro nom), lotin/kirill, imlo xatolari bilan.

  metformin = Метформин = metformin gidroxlorid;  paratsetamol = парацетамол = paracetamol
Qo'shimcha: ro'yxatdan o'tish raqami (DV/X 12345/01/25), ishlab chiqaruvchi, analoglar (bir xil MNN).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd
from rapidfuzz import fuzz, process

from app.textnorm import translit_key

# Savolda uchraydigan, dori nomi bo'lmagan so'zlar (uz lotin/kirill, ru)
STOPWORDS = set(
    """
    narx narxi narxini narxlari narxlar narxda qancha qanchadan qanaqa qaysi necha turadi turadimi sotiladi
    sotish sotib olish dori dorining dorini dorisi dorilar dorilari dorixona dorixonada dorixonalar apteka
    tabletka tabletkasi tabletkalar kapsula sirop sirob ampula ukol inyeksiya maz krem gel tomchi eritma
    mg ml gr g dona paket upakovka quti blister ulgurji chakana chegaraviy referent eng arzon qimmat
    analog analogi analoglari analogini orinbosar urnini ornini bosuvchi muqobil ishlab chiqaruvchi chiqargan
    kim kimlar qayerda haqida malumot ber bering korsat kursat ayt ayting menga bizga uchun bilan va yoki
    bormi bor yoq kerak edi ekan qilib qiladi narxlarini solishtir solishtirish royxat royxatdan raqami
    nomi xalqaro mnn savdo dorivor preparat preparati vosita vositasi vositalari
    цена цены цену стоимость сколько стоит стоят почем аптека аптеке лекарство лекарства препарат препарата
    таблетки таблетка капсулы сироп мазь раствор ампулы аналог аналоги аналогов заменитель производитель
    оптовая розничная предельная референтная дешевле дорогой самый какой какая какие где найти покажи
    скажите подскажите пожалуйста про о об и или для на в с по мне нам есть ли нет
    нарх нархи қанча дори дорилар дорихона
    """.split()
)

_STOP_STEMS = ("narx", "dorixona", "dorilar", "qancha", "sotil", "analog", "цен", "стоим", "аптек", "лекарств",
               "препарат", "аналог", "litsenz", "лиценз", "ochmoq", "ochish", "ochsam", "tuman", "viloyat",
               "shahar", "shahri", "xarajat", "hisobla")


def _is_stop_stem(low: str) -> bool:
    return any(low.startswith(s) for s in _STOP_STEMS)


_REG_RE = re.compile(r"\b(DV|ДВ)\s*/?\s*([MXМХ])\s*/?\s*(\d{4,6})\s*/\s*(\d{2})\s*/\s*(\d{2})\b", re.I)
_WORD_RE = re.compile(r"[\w'’ʻ`\-®]+", re.U)


def _name_key(s: str) -> str:
    """Savdo nomi kaliti: ® va raqamli dozalarni olib tashlaydi."""
    s = re.sub(r"[®™]", " ", s or "")
    s = re.sub(r"\b\d+([.,]\d+)?\s*(mg|мг|ml|мл|mkg|мкг|%|g|г)?\b", " ", s, flags=re.I)
    return translit_key(s)


def _mnn_parts(mnn: str) -> list[str]:
    if not isinstance(mnn, str):
        return []
    return [p.strip() for p in re.split(r"\s*(?:\+|,|;| и )\s*", mnn) if p.strip()]


@dataclass
class DrugMatch:
    query: str
    match_type: str          # trade | mnn | reg | manufacturer
    name: str                # topilgan nom (asl yozilishi)
    key: str
    score: float
    rows: pd.DataFrame = field(repr=False, default=None)  # type: ignore[assignment]


class DrugIndex:
    def __init__(self, prices: pd.DataFrame):
        self.df = prices.reset_index(drop=True).copy()
        self.df["name_key"] = self.df["trade_name"].fillna("").map(_name_key)
        # nom -> qatorlar
        self.trade_keys: dict[str, list[int]] = {}
        self.trade_display: dict[str, str] = {}
        for i, (k, n) in enumerate(zip(self.df["name_key"], self.df["trade_name"])):
            if k:
                self.trade_keys.setdefault(k, []).append(i)
                self.trade_display.setdefault(k, n)
        self.mnn_keys: dict[str, list[int]] = {}
        self.mnn_display: dict[str, str] = {}
        self.df["mnn_full_key"] = self.df["mnn"].fillna("").map(translit_key)
        for i, m in enumerate(self.df["mnn"].fillna("")):
            for part in _mnn_parts(m):
                k = translit_key(part)
                if len(k) >= 3:
                    self.mnn_keys.setdefault(k, []).append(i)
                    self.mnn_display.setdefault(k, part)
        self.manu_keys: dict[str, list[int]] = {}
        self.manu_display: dict[str, str] = {}
        for i, m in enumerate(self.df["manufacturer"].fillna("")):
            k = translit_key(re.sub(r"\b(ООО|АО|ОАО|ЗАО|СП|ЧП|ИП|LLC|Ltd|Pvt|GmbH|Inc|Co|S\.A|LTD|MChJ|XK)\b\.?", " ", m))
            if k:
                self.manu_keys.setdefault(k, []).append(i)
                self.manu_display.setdefault(k, m)
        self._trade_list = list(self.trade_keys)
        self._mnn_list = list(self.mnn_keys)
        self._manu_list = list(self.manu_keys)
        self.df["reg_norm"] = self.df["reg_number"].fillna("").str.upper().str.replace(r"\s+", "", regex=True)

    # ------------------------------------------------------------------
    @staticmethod
    def candidate_terms(text: str) -> list[str]:
        """Savoldan dori nomi bo'lishi mumkin bo'lgan 1-3 so'zli bo'laklar."""
        words = [w.strip("-'’ʻ`") for w in _WORD_RE.findall(text)]
        words = [w for w in words if w]
        keep = []
        for w in words:
            k = translit_key(w)
            low = re.sub(r"['’ʻ`‘]", "", w.lower())
            if low in STOPWORDS or k in STOPWORDS or len(k) < 4 or k.isdigit() or _is_stop_stem(low):
                keep.append(None)
            else:
                keep.append(w)
        terms = []
        n = len(keep)
        for size in (3, 2, 1):
            for i in range(n - size + 1):
                chunk = keep[i:i + size]
                if all(chunk):
                    terms.append(" ".join(chunk))  # type: ignore[arg-type]
        return terms

    def _match_list(self, key: str, keys: list[str], limit: int = 5) -> list[tuple[str, float]]:
        res = process.extract(key, keys, scorer=fuzz.ratio, limit=limit)
        out = [(k, float(s)) for k, s, _ in res]
        # boshlanishi mos (masalan, "nurofen" -> "nurofen ekspress")
        if len(key) >= 5:
            for k in keys:
                if k.startswith(key + " ") or (k.startswith(key) and len(k) - len(key) <= 3):
                    out.append((k, 96.0 if k != key else 100.0))
        best: dict[str, float] = {}
        for k, s in out:
            best[k] = max(best.get(k, 0), s)
        return sorted(best.items(), key=lambda x: -x[1])[:limit]

    def find(self, text: str, min_score: float = 86.0) -> list[DrugMatch]:
        """Savoldan dori(lar)ni topadi. Eng ishonchli moslar birinchi."""
        matches: list[DrugMatch] = []
        m = _REG_RE.search(text)
        if m:
            letter = {"М": "M", "Х": "X"}.get(m.group(2).upper(), m.group(2).upper())
            reg = f"DV/{letter}{m.group(3)}/{m.group(4)}/{m.group(5)}"
            rows = self.df[self.df["reg_norm"] == reg]
            if len(rows):
                matches.append(DrugMatch(m.group(0), "reg", rows.iloc[0]["trade_name"], reg, 100.0, rows))
        seen: set[tuple[str, str]] = set()
        for term in self.candidate_terms(text):
            key = _name_key(term)
            if len(key) < 4:
                continue
            for k, s in self._match_list(key, self._trade_list, 3):
                if s >= min_score and ("trade", k) not in seen:
                    seen.add(("trade", k))
                    matches.append(DrugMatch(term, "trade", self.trade_display[k], k, s,
                                             self.df.loc[self.trade_keys[k]]))
            mk = translit_key(term)
            for k, s in self._match_list(mk, self._mnn_list, 3):
                if s >= min_score and ("mnn", k) not in seen:
                    seen.add(("mnn", k))
                    matches.append(DrugMatch(term, "mnn", self.mnn_display[k], k, s,
                                             self.df.loc[sorted(set(self.mnn_keys[k]))]))
        matches.sort(key=lambda x: (-x.score, -len(x.key), x.match_type != "mnn"))
        # bir xil so'rov bo'lagi uchun faqat eng yaxshi turdagi moslar
        out: list[DrugMatch] = []
        used_terms: dict[str, float] = {}
        for mt in matches:
            if mt.match_type == "reg":
                out.append(mt)
                continue
            top = used_terms.get(mt.query)
            if top is not None and mt.score < top - 4:
                continue
            # uzunroq bo'lak (masalan "nurofen forte") qisqasini yopadi
            if any(mt.query != q and mt.query in q and s >= mt.score for q, s in used_terms.items()):
                continue
            used_terms[mt.query] = max(used_terms.get(mt.query, 0), mt.score)
            out.append(mt)
        return out[:6]

    def find_manufacturer(self, text: str, min_score: float = 88.0) -> list[DrugMatch]:
        out = []
        for term in self.candidate_terms(text):
            key = translit_key(term)
            if len(key) < 4:
                continue
            res = process.extract(key, self._manu_list, scorer=fuzz.partial_ratio, limit=3)
            for k, s, _ in res:
                if s >= min_score and len(key) >= 0.5 * min(len(k), 12):
                    out.append(DrugMatch(term, "manufacturer", self.manu_display[k], k, float(s),
                                         self.df.loc[self.manu_keys[k]]))
        out.sort(key=lambda x: -x.score)
        uniq, seen = [], set()
        for m in out:
            if m.key not in seen:
                seen.add(m.key)
                uniq.append(m)
        return uniq[:3]

    def analogs(self, rows: pd.DataFrame, limit: int = 12) -> pd.DataFrame:
        """Bir xil MNN (to'liq tarkib) bo'lgan boshqa savdo nomlari, eng arzon chakana narx bo'yicha."""
        if rows is None or not len(rows):
            return self.df.iloc[0:0]
        mkeys = set(rows["mnn_full_key"].dropna())
        names = set(rows["name_key"])
        a = self.df[self.df["mnn_full_key"].isin(mkeys) & ~self.df["name_key"].isin(names)]
        a = a.sort_values("retail_uzs")
        return a.drop_duplicates(subset=["name_key", "package"]).head(limit)

    @staticmethod
    def row_source(r) -> dict:
        return {
            "type": "excel",
            "file": r["source"] if isinstance(r["source"], str) else "referent-prices.xlsx",
            "sheet": r.get("source_sheet"),
            "row": int(r["source_row"]) if r.get("source_row") == r.get("source_row") else None,
            "updated": r.get("fetched_at"),
        }

    @staticmethod
    def row_public(r) -> dict:
        def num(v):
            return None if v is None or v != v else round(float(v), 2)
        return {
            "trade_name": r["trade_name"], "mnn": r["mnn"], "manufacturer": r["manufacturer"],
            "package": r["package"], "dosage_form": r.get("dosage_form"), "reg_number": r["reg_number"],
            "currency": r["currency"], "ceiling_price": num(r["ceiling_price"]),
            "wholesale_uzs": num(r["wholesale_uzs"]), "retail_uzs": num(r["retail_uzs"]),
            "source_row": int(r["source_row"]) if r["source_row"] == r["source_row"] else None,
        }
