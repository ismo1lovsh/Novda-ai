"""Litsenziya talablari ro'yxati (checklist) — lex.uz indeksidan, o'ylab topilmaydi.

Manba: Vazirlar Mahkamasining litsenziyalash bo'yicha Yagona nizomi, 29-ilova (farmatsevtika faoliyati):
  5-band — taqdim etiladigan hujjatlar (a, b);
  9-band — litsenziya talablari va shartlari (a ... o).
Har bir band matni bazadagi so'zma-so'z matn; sarlavha — matnning birinchi qismi (qisqartirilgan).
"*" bilan belgilangan talablar — hujjatda "qo'pol ravishda buzish deb hisoblanadigan" talablar.
"""
from __future__ import annotations

import re

import pandas as pd

DOC_KEY = "licensing_unified"
ANNEX = "29-ilova"
# o'zbek lotin alifbosidagi band harflari tartibi (hujjatdagidek)
LETTERS = ["a", "b", "v", "g", "d", "e", "j", "z", "i", "y", "k", "l", "m", "n", "o"]
_ITEM_RE = re.compile(r"(?:(?<=^)|(?<=[\s;:*]))(" + "|".join(LETTERS) + r")\)\s+")


def _short(text: str, limit: int = 110) -> str:
    t = re.split(r"[:;]", text, maxsplit=1)[0].strip().rstrip("*").strip()
    if len(t) <= limit:
        return t[0].upper() + t[1:] if t else t
    cut = t[:limit].rsplit(" ", 1)[0]
    return (cut[0].upper() + cut[1:]).rstrip(",") + "…"


def _split_items(text: str) -> list[tuple[str, str]]:
    """'a) ...; b) ...' -> [(a, ...), (b, ...)] — faqat harflar tartib bo'yicha kelganda."""
    out: list[tuple[str, str]] = []
    marks = [m for m in _ITEM_RE.finditer(text)]
    # ketma-ketlik bo'yicha filtr: keyingi harf kutilgan harf bo'lsa qabul qilinadi
    good = []
    expect = 0
    for m in marks:
        letter = m.group(1)
        if expect < len(LETTERS) and letter == LETTERS[expect]:
            good.append(m)
            expect += 1
    for i, m in enumerate(good):
        end = good[i + 1].start() if i + 1 < len(good) else len(text)
        body = text[m.end():end].strip()
        out.append((m.group(1), body))
    return out


def _band_text(chunks: pd.DataFrame, band: str) -> tuple[str, str | None]:
    rows = chunks[chunks["article"].astype(str) == f"{ANNEX}, {band}-band"].copy()
    if rows.empty:
        return "", None
    if "part" in rows.columns:
        rows = rows.sort_values("part")
    text = " ".join(str(t) for t in rows["text"])
    text = re.sub(rf"^\s*{band}\.\s*[^:]+:\s*", "", text, count=1)  # "9. Litsenziya talablari va shartlari:"
    return text, rows.iloc[0]["url"]


def checklist(law_chunks: pd.DataFrame, lang: str = "uz") -> dict:
    d = law_chunks[(law_chunks["doc_key"] == DOC_KEY) & law_chunks["article"].astype(str).str.startswith(ANNEX)]
    d_lang = d[d["lang"] == ("ru" if lang == "ru" else "uz")]
    note = None
    if d_lang.empty:
        d_lang = d[d["lang"] == "uz"]
        note = "Текст приложения 29 в базе есть только на узбекском языке." if lang == "ru" else None
    if d_lang.empty:
        return {"items": [], "doc_title": None, "url": None, "lang_note": note}
    row0 = d_lang.iloc[0]
    items = []
    for band, group in (("5", "docs"), ("9", "req")):
        text, url = _band_text(d_lang, band)
        for letter, body in _split_items(text):
            critical = bool(re.search(r"\*[\s;.,]*$", body))
            body = re.sub(r"[\s;.,*]+$", "", body)
            items.append({"id": f"{band}{letter}", "group": group, "article": f"{ANNEX}, {band}-band {letter})",
                          "title": _short(body), "text": body, "critical": critical, "url": url})
    return {"items": items, "doc_title": row0["doc_title"], "doc_number": row0.get("doc_number"),
            "doc_date": row0.get("doc_date"), "url": row0["url"], "lang_note": note,
            "fetched_at": row0.get("fetched_at")}
