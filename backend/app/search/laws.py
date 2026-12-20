"""Qonun hujjatlari bo'yicha BM25 qidiruv (o'zbek lotin/kirill va rus tillari bitta kalitga keltiriladi).

Har bir bo'lak — bitta modda/band (lex.uz). Natijada modda matni o'zgarishsiz qaytariladi (iqtibos uchun).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

import pandas as pd

from app.textnorm import translit_key

STOP = set(
    """
    va bilan uchun boyicha buyicha qanday qaysi nima nimalar bor kerak mi mumkin edi ham yoki agar bu shu
    ular uning ushbu tomonidan hamda etib qilib qiladi qilinadi boladi bolgan bolsa haqida togrisida
    menga bizga bering ayting qanaqa necha qancha
    и в во на для по с со о об от до из к ко а но же ли что как какие какой какая каким это эти этот
    при также либо или не нет быть является являются которые который которая настоящего настоящий
    """.split()
)

# Uzbek/rus so'z oxirlari — oddiy "stem" (prefiks) bilan almashtiriladi
STEM_LEN = 5

# Mavzu bo'yicha so'zlar: so'rovda uchrasa, shu mavzudagi hujjatlar biroz ustunlik oladi
TOPIC_HINTS = {
    "licensing": ["litsenz", "licenz", "лиценз", "ruxsat", "ariza"],
    "fee": ["davlat boj", "yigim", "boj", "пошлин", "сбор", "bhm", "bazaviy", "базов"],
    "customs": ["bojxona", "import", "таможн", "импорт", "olib kirish", "ввоз"],
    "tax": ["soliq", "imtiyoz", "налог", "льгот", "qqs", "ндс"],
    "registration": ["royxatdan", "registrats", "регистрац", "davlat royxat"],
    "certification": ["sertifikat", "сертифик", "sifat", "качеств"],
    "prices": ["narx", "referent", "цен", "референт", "ustama", "надбав"],
    "fines": ["jarima", "javobgarlik", "штраф", "ответственн"],
    "requirements": ["talab", "требован", "maydon", "площад", "xodim", "farmatsevt", "провизор"],
    "law": ["qonun", "закон"],
}


# Ruscha so'rovlar uchun o'zbekcha atamalar (ba'zi ilovalarning rasmiy ruscha matni lex.uz'da yo'q)
RU_UZ_TERMS = [
    (r"лиценз", "litsenziya"), (r"аптек", "dorixona"), (r"требован", "talablar"), (r"услови", "shartlari"),
    (r"лекарств", "dori vositalari"), (r"медицинск\w* издели", "tibbiy buyumlar"), (r"таможн", "bojxona"),
    (r"налог", "soliq"), (r"льгот", "imtiyoz"), (r"пошлин", "davlat boji"), (r"сбор", "yig'im"),
    (r"штраф", "jarima"), (r"регистрац", "ro'yxatdan o'tkazish"), (r"сертифик", "sertifikatlashtirish"),
    (r"цен", "narx"), (r"референт", "referent"), (r"площад", "maydon"), (r"фармацевт", "farmatsevt"),
    (r"провизор", "provizor"), (r"ввоз|импорт", "olib kirish import"), (r"документ", "hujjatlar"),
    (r"заявлен", "ariza"), (r"базов\w* расчетн", "bazaviy hisoblash miqdori"), (r"сотрудник|персонал", "xodim"),
    (r"помещени", "bino xona"), (r"филиал", "filial"), (r"рецепт", "retsept"), (r"хранени", "saqlash"),
]


def expand_ru(query: str) -> str:
    low = (query or "").lower()
    extra = [uz for pat, uz in RU_UZ_TERMS if re.search(pat, low)]
    return query + (" " + " ".join(extra) if extra else "")


def tokenize(text: str) -> list[str]:
    key = translit_key(text or "")
    out = []
    for w in key.split():
        if len(w) < 2 or w in STOP:
            continue
        if w.isdigit():
            out.append(w)
            continue
        out.append(w[:STEM_LEN])
    return out


@dataclass
class LawHit:
    chunk: dict
    score: float


class LawIndex:
    def __init__(self, chunks: pd.DataFrame, docs: pd.DataFrame | None = None, k1: float = 1.4, b: float = 0.7):
        self.chunks = chunks.reset_index(drop=True)
        self.docs = docs
        self.k1, self.b = k1, b
        self.tf: list[Counter] = []
        self.len: list[int] = []
        df: Counter = Counter()
        for r in self.chunks.itertuples():
            head = " ".join(str(x) for x in [r.doc_title, r.article_title or "", r.chapter or "", r.annex or ""] if x)
            toks = tokenize(r.text) + tokenize(head) * 2
            c = Counter(toks)
            self.tf.append(c)
            self.len.append(len(toks))
            df.update(c.keys())
        n = len(self.chunks)
        self.avg = sum(self.len) / max(n, 1)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def topics_for(self, query: str) -> set[str]:
        low = translit_key(query)
        raw = (query or "").lower()
        out = set()
        for topic, hints in TOPIC_HINTS.items():
            for h in hints:
                if h in low or h in raw:
                    out.add(topic)
        return out

    def search(self, query: str, lang: str | None = None, k: int = 5, topics: set[str] | None = None,
               doc_keys: set[str] | None = None) -> list[LawHit]:
        if lang == "ru" or re.search(r"[а-яё]", (query or "").lower()) and not re.search(r"[ўқғҳ]", query.lower()):
            query = expand_ru(query)
        q = tokenize(query)
        if not q:
            return []
        topics = topics if topics is not None else self.topics_for(query)
        scores = []
        for i, c in enumerate(self.tf):
            s = 0.0
            dl = self.len[i]
            for t in q:
                f = c.get(t)
                if not f:
                    continue
                idf = self.idf.get(t, 0.0)
                s += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avg))
            if s <= 0:
                continue
            row = self.chunks.iloc[i]
            if doc_keys and row["doc_key"] not in doc_keys:
                continue
            if topics and row["topic"] in topics:
                s *= 1.35
            if lang and row["lang"] == lang:
                s *= 1.15
            # dorixona (chakana) litsenziyasi — 29-ilova; ulgurji/ishlab chiqarish (28-ilova) ozroq
            if row["doc_key"] == "licensing_unified" and isinstance(row["annex"], str):
                if row["annex"].strip() == "29":
                    s *= 1.25
            scores.append((s, i))
        scores.sort(reverse=True)
        hits: list[LawHit] = []
        seen: set[tuple] = set()
        for s, i in scores:
            row = _clean(self.chunks.iloc[i].to_dict())
            # bir modda ikki tilda bo'lsa — so'ralgan tildagisini olamiz
            key = (row["doc_key"], row["article"], row.get("part"))
            if key in seen:
                continue
            seen.add(key)
            hits.append(LawHit(row, round(s, 3)))
            if len(hits) >= k:
                break
        if lang:
            hits = [self._prefer_lang(h, lang) for h in hits]
        return hits

    def _prefer_lang(self, h: LawHit, lang: str) -> LawHit:
        c = h.chunk
        if c["lang"] == lang:
            return h
        alt = self.chunks[(self.chunks.doc_key == c["doc_key"]) & (self.chunks.lang == lang)
                          & (self.chunks.article_num.astype(str) == str(c["article_num"]))
                          & (self.chunks.annex.fillna("") == (c.get("annex") or ""))
                          & (self.chunks.part == c.get("part", 1))]
        if len(alt):
            return LawHit(_clean(alt.iloc[0].to_dict()), h.score)
        return h

    def full_article(self, doc_key: str, article: str, lang: str | None = None) -> list[dict]:
        sub = self.chunks[(self.chunks.doc_key == doc_key) & (self.chunks.article == article)]
        if lang and (sub.lang == lang).any():
            sub = sub[sub.lang == lang]
        return [_clean(r) for r in sub.sort_values("part").to_dict("records")]


def _clean(d: dict) -> dict:
    return {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in d.items()}
