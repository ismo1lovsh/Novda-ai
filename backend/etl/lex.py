"""lex.uz (Milliy huquqiy axborot bazasi) dan qonun hujjatlarini topish, tasdiqlash va bo'laklash.

Ish tartibi:
  1) Har bir kerakli hujjat turi uchun lex.uz ichki qidiruvi (/uz/search/nat?query=...) ishlatiladi.
  2) Natijadagi hujjat sahifasi ochiladi: nomi, turi, raqami, sanasi, kuchga kirish sanasi,
     "Hujjat kuchini yo'qotgan" belgisi tekshiriladi. Nom kutilgan iboralarga mos kelmasa — rad etiladi.
  3) O'zbekcha (lotin) va ruscha matn yuklanadi (ruscha ID sahifadagi "На русском" tugmasidan olinadi).
  4) Matn moddalar/bandlar bo'yicha bo'laklanadi: har bo'lakda hujjat, modda, til, havola, yuklangan sana.

Saytga hurmat: so'rovlar orasida 1.5 soniya, xom sahifalar data/raw/lex/ ga yoziladi va qayta yuklanmaydi.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from urllib.parse import quote

from selectolax.lexbor import LexborHTMLParser

from app.textnorm import clean_display
from etl.http import fetch

BASE = "https://lex.uz"
APOS = "[‘'ʻ’`]"


@dataclass
class DocSpec:
    key: str                     # ichki kalit
    topic: str                   # law | licensing | requirements | registration | certification | customs | tax | fee | prices | fines
    queries: list[str]           # lex.uz qidiruv so'rovlari (o'zbekcha)
    title_must: list[str]        # nomda bo'lishi shart bo'lgan iboralar (regex, kichik harf)
    known_id: str | None = None  # oldindan ma'lum bo'lsa (baribir sahifa ochilib tasdiqlanadi)
    filter_keywords: list[str] | None = None  # katta kodekslar: faqat shu so'zlar bor moddalar
    annex_filter: str | None = None  # ilovalar: faqat nomi shu regex'ga mos ilovalar olinadi
    max_chunks: int | None = None
    note: str = ""


DOC_SPECS: list[DocSpec] = [
    DocSpec(
        key="law_medicines",
        topic="law",
        queries=["Dori vositalari va farmatsevtika faoliyati toʻgʻrisida"],
        title_must=[r"dori vositalari va farmatsevtika faoliyati"],
        known_id="-2856464",
        note="Qonun (yangi tahrir, O'RQ-399)",
    ),
    DocSpec(
        key="licensing_unified",
        topic="licensing",
        queries=["Maxsus elektron tizim orqali ayrim faoliyat turlarini litsenziyalash tartibi toʻgʻrisidagi yagona nizom"],
        title_must=[r"litsenziyalash tartibi", r"yagona nizom"],
        known_id="-5870213",
        filter_keywords=[
            "farmatsevt", "dori", "dorixona", "tibbiy buyum", "tibbiy jihoz", "provizor", "farmatsevt",
            "litsenziya", "davlat boji", "bazaviy hisoblash", "talab", "maydon", "kvadrat",
            "фармацевт", "лекарств", "аптек", "медицинских изделий", "провизор", "лиценз",
            "государственн\\w* пошлин", "базовой расчетной", "требовани", "площад",
        ],
        annex_filter=r"(farmatsevt|dori vosita|фармацевт|лекарствен)",
        note="VMQ 80-son: litsenziyalash yagona nizomi (farmatsevtika faoliyati ilovasi bilan)",
    ),
    DocSpec(
        key="licensing_law",
        topic="licensing",
        queries=["Litsenziyalash, ruxsat berish va xabardor qilish tartib-taomillari toʻgʻrisida"],
        title_must=[r"^.{0,5}litsenziyalash, ruxsat berish va xabardor qilish tartib-taomillari to.g.risida"],
        known_id="-5511879",
        filter_keywords=None,
        note="Litsenziyalash to'g'risidagi qonun",
    ),
    DocSpec(
        key="registration",
        topic="registration",
        queries=["Dori vositalarini davlat roʻyxatidan oʻtkazish tartibi toʻgʻrisidagi", "dori vositalarini davlat roʻyxatidan oʻtkazish"],
        title_must=[r"dori vositalari\w* davlat ro.yxatidan o.tkazish tartibi"],
        known_id="-7853907",
        note="Dori vositalarini davlat ro'yxatidan o'tkazish nizomi",
    ),
    DocSpec(
        key="certification",
        topic="certification",
        queries=[
            "dori vositalari sifatini nazorat qilish", "dori vositalarini sertifikatlash",
            "farmatsevtika mahsulotlari sertifikatlash",
        ],
        title_must=[r"farmatsevtika mahsulotlarini sertifikatlashtirish"],
        known_id="-6194223",
        note="Sertifikatlash / sifat nazorati",
    ),
    DocSpec(
        key="referent_prices",
        topic="prices",
        queries=["referent narx", "dori vositalari narxlarini davlat tomonidan tartibga solish", "referent narxlar"],
        title_must=[r"(referent narx|narxlar\w* (davlat tomonidan )?tartibga sol)"],
        note="Referent narxlar / narxlarni tartibga solish",
    ),
    DocSpec(
        key="customs_code",
        topic="customs",
        queries=["Bojxona kodeksini tasdiqlash toʻgʻrisida"],
        title_must=[r"bojxona kodeksi"],
        known_id="-2876354",
        filter_keywords=[
            "erkin muomala", "import", "ruxsat beruvchi", "sertifikat", "dori", "farmatsevt",
            "bojxona deklaratsiya", "bojxona to.lov", "imtiyoz", "tibbiy",
            "свободного обращения", "свободное обращение", "импорт", "разрешительн", "сертификат", "лекарств",
            "фармацевт", "таможенн\\w* деклараци", "таможенн\\w* платеж", "льгот", "медицинск",
        ],
        max_chunks=60,
        note="Bojxona kodeksi (import, deklaratsiya, ruxsat beruvchi hujjatlar)",
    ),
    DocSpec(
        key="tax_code",
        topic="tax",
        queries=["Soliq kodeksini tasdiqlash toʻgʻrisida"],
        title_must=[r"soliq kodeksi"],
        known_id="-4674902",
        filter_keywords=[r"\bdori vosita", "farmatsevt", "tibbiy buyum", "tibbiy jihoz", r"\bdorixona",
                         "лекарственн", "фармацевт", "медицинских изделий", "медицинской техники", r"\bаптек"],
        max_chunks=40,
        note="Soliq kodeksi (dori vositalariga tegishli moddalar)",
    ),
    DocSpec(
        key="state_duty",
        topic="fee",
        queries=["Davlat boji toʻgʻrisida"],
        title_must=[r"^.{0,5}davlat boji to.g.risida"],
        known_id="-4680944",
        filter_keywords=["litsenziya", "farmatsevt", "dori", "bazaviy hisoblash miqdori",
                         "лиценз", "фармацевт", "лекарств", "базовой расчетной величин"],
        max_chunks=30,
        note="Davlat boji (litsenziya uchun yig'im)",
    ),
    DocSpec(
        key="admin_code",
        topic="fines",
        queries=["Maʼmuriy javobgarlik toʻgʻrisidagi kodeksni tasdiqlash"],
        title_must=[r"ma.muriy javobgarlik to.g.risidagi kodeks"],
        known_id="-97664",
        filter_keywords=["dori", "farmatsevt", "dorixona", "litsenziya", "лекарств", "фармацевт", "аптек", "лиценз"],
        max_chunks=40,
        note="Ma'muriy javobgarlik kodeksi (jarimalar)",
    ),
    DocSpec(
        key="pharma_regulation_2023",
        topic="requirements",
        queries=["Farmatsevtika sohasini tartibga solish boʻyicha qoʻshimcha chora-tadbirlar toʻgʻrisida"],
        title_must=[r"farmatsevtika sohasini tartibga solish"],
        known_id="-6774915",
        note="Farmatsevtika sohasini tartibga solish (qo'shimcha chora-tadbirlar)",
    ),
    DocSpec(
        key="circulation_2025",
        topic="requirements",
        queries=["Dori vositalari va tibbiy jihozlar muomalasini tartibga solishga doir qoʻshimcha chora-tadbirlar"],
        title_must=[r"dori vositalari va tibbiy jihozlar muomalasini tartibga solish"],
        known_id="-7697210",
        note="Dori vositalari va tibbiy jihozlar muomalasi",
    ),
    DocSpec(
        key="bhm_2026",
        topic="fee",
        queries=[],
        title_must=[r"."],
        known_id="-8283656",
        filter_keywords=["bazaviy hisoblash miqdori", "базовой расчетной величины", "базовая расчетная величина"],
        max_chunks=10,
        note="PF-115 (23.06.2026): bazaviy hisoblash miqdori (BHM) — litsenziya yig'imi va davlat boji shundan hisoblanadi",
    ),
]


# ---------------------------------------------------------------- parser

@dataclass
class LexDoc:
    lex_id: str
    url: str
    title: str
    act_form: str | None = None
    number: str | None = None
    date: str | None = None
    entry_into_force: str | None = None
    in_force: bool = True
    lost_force_date: str | None = None
    ru_id: str | None = None
    lang: str = "uz"
    elements: list[dict] = field(default_factory=list)
    fetched_at: str | None = None


_TITLE_RE = re.compile(r"^\s*(?P<num>[^\s]+)-сон\s+(?P<date>\d{2}\.\d{2}\.\d{4})\.\s*(?P<title>.+)$")
_HDR_RE = re.compile(r"(?P<form>.+?),\s*(?P<date>\d{2}\.\d{2}\.\d{4})\s*yildagi\s+(?P<num>\S+?)-son", re.I)
_HDR_RU_RE = re.compile(r"(?P<form>.+?)\s+от\s+(?P<date>\d{2}\.\d{2}\.\d{4})\s*г?\.?\s*№\s*(?P<num>\S+)", re.I)


def doc_url(lex_id: str, lang: str = "uz") -> str:
    return f"{BASE}/docs/{lex_id}" if lang == "uz" else f"{BASE}/ru/docs/{lex_id}"


def _validate_html(body: bytes) -> bool:
    return b"<title>" in body[:20000] and len(body) > 5000


def fetch_doc(lex_id: str, lang: str = "uz") -> LexDoc:
    url = doc_url(lex_id, lang)
    html = fetch(url, "lex", suffix=".html", timeout=120, validate=_validate_html).decode("utf-8", "replace")
    tree = LexborHTMLParser(html)
    raw_title = clean_display(tree.css_first("title").text(strip=True) if tree.css_first("title") else "")
    doc = LexDoc(lex_id=lex_id, url=url, title=raw_title, lang=lang, fetched_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
    m = _TITLE_RE.match(raw_title)
    if m:
        doc.title = m.group("title").strip()
        doc.number = m.group("num")
        doc.date = m.group("date")
    else:
        m2 = re.match(r"^\s*(?P<title>.+?)\s*$", raw_title)
        doc.title = m2.group("title") if m2 else raw_title
    for n in tree.css(".docHeader__item"):
        txt = clean_display(n.text(separator=" ", strip=True))
        hm = _HDR_RE.search(txt) or _HDR_RU_RE.search(txt)
        if hm and not doc.act_form:
            doc.act_form = hm.group("form").strip()
            doc.date = doc.date or hm.group("date")
            doc.number = doc.number or hm.group("num")
        em = re.search(r"(Кучга кириш санаси|Kuchga kirish sanasi|Дата вступления в силу)\s*(\d{2}\.\d{2}\.\d{4})", txt)
        if em:
            doc.entry_into_force = em.group(2)
    lost = re.search(
        rf"(Hujjat kuchini yo{APOS}qotgan|Ҳужжат кучини йўқотган|Документ утратил силу)\s*(?:&nbsp;|\s)*(\d{{2}}\.\d{{2}}\.\d{{4}})",
        html,
    )
    if lost:
        doc.in_force = False
        doc.lost_force_date = lost.group(2)
    ru = re.search(r"openUrl\('/docs/(-?\d+)'\)\"\s*title=\"На русском\"", html)
    if ru:
        doc.ru_id = ru.group(1)

    # matn elementlari
    for n in tree.css("div.lx_elem"):
        cls = (n.attributes.get("class") or "").split()
        kind = cls[0] if cls else ""
        for tool in n.css(".lx_elem3, .lx_no_select, script, style"):
            tool.decompose()
        text = clean_display(n.text(separator=" ", strip=True))
        if not text:
            continue
        m_id = re.search(r"lx_mo\(event,\s*(-?\d+)\)", n.html or "")
        doc.elements.append({"kind": kind, "text": text, "elem_id": m_id.group(1) if m_id else None})
    return doc


def search(query: str, limit: int = 15) -> list[tuple[str, str]]:
    url = f"{BASE}/uz/search/nat"
    html = fetch(url, "lex", params={"query": query}, suffix=".html", validate=_validate_html).decode("utf-8", "replace")
    tree = LexborHTMLParser(html)
    out: list[tuple[str, str]] = []
    seen = set()
    for a in tree.css("a"):
        h = a.attributes.get("href") or ""
        m = re.search(r"/docs/(-?\d+)\?query=", h)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        out.append((m.group(1), clean_display(a.text(strip=True))))
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- bo'laklash

_ARTICLE_RE = re.compile(r"^(\d+(?:[-–]\d+)?)\s*[-–]?\s*(modda|статья)\b\.?\s*(.*)$", re.I)
_ARTICLE_RU_RE = re.compile(r"^(Статья)\s+(\d+(?:[-–]\d+)?)\.?\s*(.*)$", re.I)
_POINT_RE = re.compile(r"^(\d{1,3}(?:[\.\d]{0,4})?)\.\s+\S")
_CHAPTER_RE = re.compile(r"^(\d+|[IVXLC]+)[-–]?\s*(bob|bo.lim|глава|раздел)\b|^(глава|раздел)\s+\d+", re.I)
_ANNEX_RE = re.compile(r"(\d+)\s*[-–]\s*(ILOVA|илова|ilova)|ПРИЛОЖЕНИЕ\s*(N|№)?\s*(\d+)", re.I)
_SKIP_KINDS = {"SIGNATURE", "ACT_ESSENTIAL_ELEMENTS", "ACT_ESSENTIAL_ELEMENTS_NUM", "GRIF_PARLAMENT",
               "ACT_FORM", "CHANGES_ORIGINS", "INDEXES_ON_REF", "FOOTNOTE", "ACCEPTING_BODY"}


def chunk_doc(doc: LexDoc, spec: DocSpec) -> list[dict]:
    """Moddalar (qonun/kodeks) yoki bandlar (nizom, ilova-pasport) bo'yicha bo'laklash."""
    chunks: list[dict] = []
    chapter: str | None = None
    annex: str | None = None
    annex_title: str | None = None
    skip_annex = False
    cur: dict | None = None
    annex_re = re.compile(spec.annex_filter, re.I) if spec.annex_filter else None

    def flush():
        nonlocal cur
        if cur and cur["text_parts"]:
            text = "\n".join(cur["text_parts"]).strip()
            if len(text) > 30:
                chunks.append({**{k: v for k, v in cur.items() if k != "text_parts"}, "text": text})
        cur = None

    def new_cur(label, num, title, elem_id, parts=None):
        return {
            "article": label, "article_num": num, "article_title": (title or "")[:300],
            "chapter": chapter, "annex": annex, "annex_title": annex_title,
            "elem_id": elem_id, "text_parts": list(parts or []),
        }

    def point_label(num: str) -> str:
        if doc.lang == "uz":
            pre = f"{annex}-ilova, " if annex else ("ilova, " if annex == "" else "")
            return pre + f"{num}-band"
        pre = f"приложение {annex}, " if annex else ("приложение, " if annex == "" else "")
        return pre + f"пункт {num}"

    elements = doc.elements
    kinds = [e["kind"] for e in elements]
    if "NEW_EDITION" in kinds:
        # "...qonuniga o'zgartish kiritish haqida" + yangi tahrir: faqat yangi tahrir matnini olamiz
        elements = elements[kinds.index("NEW_EDITION") + 1:]
    has_articles = any(
        _ARTICLE_RE.match(e["text"]) or _ARTICLE_RU_RE.match(e["text"])
        for e in elements
        if e["kind"] in {"CLAUSE_DEFAULT", "ACT_TEXT"}
    )
    for e in elements:
        kind, text = e["kind"], e["text"]
        if kind in _SKIP_KINDS or kind.startswith("COMMENT"):
            continue
        # --- ilova boshlanishi ("...nizomga 15-ILOVA", "ПРИЛОЖЕНИЕ № 15")
        if kind.startswith("APPL_BANNER") or (kind in {"ACT_TEXT", "TEXT_HEADER_DEFAULT"} and len(text) < 160
                                              and _ANNEX_RE.search(text) and re.search(r"(ilova|илова|приложение)\s*$|^\S*\s*(ilova|приложение)", text, re.I)):
            flush()
            am = _ANNEX_RE.search(text)
            annex = (am.group(1) or am.group(4) or "").strip() if am else ""  # "" = raqamsiz ilova
            annex_title = None
            chapter = None
            skip_annex = bool(annex_re)  # nomi kelguncha vaqtincha o'tkazib turamiz
            continue
        if kind == "ACT_TITLE_APPL":
            flush()
            annex_title = text[:250]
            chapter = annex_title
            if annex_re is not None and annex is not None:
                skip_annex = not annex_re.search(annex_title)
            continue
        if annex is not None and skip_annex:
            continue
        if kind == "TEXT_HEADER_DEFAULT" or (_CHAPTER_RE.match(text) and len(text) < 200):
            flush()
            chapter = text[:200]
            continue
        # --- ilova-pasport jadvali: "1. Litsenziya nomi: ... 2. ... 9. Litsenziya talablari..."
        if kind == "BY_DEFAULT" and annex is not None and re.match(r"^\s*1\.\s", text) \
                and not re.match(r"^\s*1\.\s*(Litsenziya|Lisenziya|Ruxsatnoma|Лицензи|Наименование)", text, re.I):
            # pasport emas, ichki jadval (masalan, xonalar maydoni) — oldingi bandning davomi
            if cur is not None:
                cur["text_parts"].append(text)
                continue
            if chunks and chunks[-1].get("annex") == annex:
                chunks[-1]["text"] += "\n" + text
                continue
        if kind == "BY_DEFAULT" and annex is not None and re.match(r"^\s*1\.\s", text):
            flush()
            pieces = re.split(r"(?:(?<=\s)|^)(\d{1,2})\.\s+(?=[A-ZА-ЯЎҚҒҲO\"“«])", text)
            # pieces: ['', '1', 'Litsenziya nomi: ...', '2', '...']
            # Bandlar ketma-ket (1, 2, 3, ...) bo'lishi shart: band ichidagi jadval raqamlari
            # (masalan, 9-band ichidagi "1. Savdo zali 16 ... 6. Hojatxona 2") oldingi bandga qo'shiladi.
            i = 1
            expected = 1
            passport: list[dict] = []
            while i < len(pieces) - 1:
                num, body = pieces[i], pieces[i + 1].strip()
                if int(num) == expected or not passport:
                    title = body.split(":", 1)[0][:120] if ":" in body[:120] else ""
                    passport.append({
                        "article": point_label(num), "article_num": num, "article_title": title,
                        "chapter": chapter, "annex": annex, "annex_title": annex_title,
                        "elem_id": e["elem_id"], "text": f"{num}. {body}",
                    })
                    expected = int(num) + 1
                else:
                    passport[-1]["text"] += f"\n{num}. {body}"
                i += 2
            chunks.extend(passport)
            continue
        art = _ARTICLE_RE.match(text) if has_articles else None
        art_ru = _ARTICLE_RU_RE.match(text) if has_articles and not art else None
        if (art or art_ru) and len(text) < 400:
            flush()
            if art:
                num, title = art.group(1), art.group(3)
                label = f"{num}-modda" if doc.lang == "uz" else f"Статья {num}"
            else:
                num, title = art_ru.group(2), art_ru.group(3)
                label = f"Статья {num}"
            cur = new_cur(label, num, title.strip(" ."), e["elem_id"])
            continue
        if not has_articles:
            pm = _POINT_RE.match(text)
            if pm:
                flush()
                num = pm.group(1).rstrip(".")
                cur = new_cur(point_label(num), num, chapter, e["elem_id"], [text])
                continue
        if cur is None:
            label = "muqaddima" if doc.lang == "uz" else "преамбула"
            if annex is not None:
                if doc.lang == "uz":
                    label = f"{annex}-ilova" if annex else "ilova"
                else:
                    label = f"приложение {annex}" if annex else "приложение"
            cur = new_cur(label, "0", chapter, e["elem_id"])
        cur["text_parts"].append(text)
    flush()

    # katta bo'laklarni ~1800 belgidan bo'lib chiqamiz (iqtibos aniq bo'lishi uchun)
    out: list[dict] = []
    for c in chunks:
        t = c["text"]
        if len(t) <= 2200:
            out.append(c)
            continue
        parts, buf = [], ""
        for para in re.split(r"\n|(?<=;)\s+(?=[a-zа-я]\)\s)", t):
            if len(buf) + len(para) > 1800 and buf:
                parts.append(buf)
                buf = ""
            buf += ("\n" if buf else "") + para
        if buf:
            parts.append(buf)
        for i, p in enumerate(parts, 1):
            out.append({**c, "text": p, "part": i})

    if spec.filter_keywords:
        kws = [k.lower() for k in spec.filter_keywords]

        def keep(c: dict) -> bool:
            if c.get("annex") is not None and annex_re is not None:
                return True  # filtrdan o'tgan ilova to'liq saqlanadi
            hay = (c["text"] + " " + (c.get("article_title") or "")).lower()
            return any(re.search(k, hay) for k in kws)

        out = [c for c in out if keep(c)]
        if spec.max_chunks and len(out) > spec.max_chunks:
            # eng ko'p kalit so'z uchragan bo'laklar qoladi (hujjatdagi tartib saqlanadi)
            def score(c: dict) -> int:
                hay = (c["text"] + " " + (c.get("article_title") or "")).lower()
                return sum(1 for k in kws if re.search(k, hay))
            ranked = sorted(range(len(out)), key=lambda i: -score(out[i]))[: spec.max_chunks]
            out = [out[i] for i in sorted(ranked)]
    if spec.max_chunks:
        out = out[: spec.max_chunks]
    for c in out:
        c.setdefault("part", 1)
    return out


# ---------------------------------------------------------------- asosiy oqim

def _apply_new_edition_title(d: LexDoc) -> None:
    """Yangi tahrirda qabul qilingan qonunlar uchun asl qonun nomini ko'rsatamiz.
    Kodekslar sarlavhasi "20.01.2016. O'zbekiston Respublikasining Bojxona kodeksi" ko'rinishida —
    sanani ajratib olamiz."""
    m = re.match(r"^(\d{2}\.\d{2}\.\d{4})\.?\s+(.+)$", d.title or "")
    if m:
        d.title = m.group(2).strip()
        if not d.date:
            d.date = m.group(1)
    kinds = [e["kind"] for e in d.elements]
    if "NEW_EDITION" in kinds and "ACT_TITLE_APPL" in kinds:
        appl = d.elements[kinds.index("ACT_TITLE_APPL")]["text"].strip()
        if d.lang == "uz":
            d.title = f"“{appl}”gi Qonun (yangi tahriri, {d.number}-son, {d.date})"
        else:
            d.title = f"Закон «{appl}» (новая редакция, № {d.number} от {d.date})"

def _title_ok(title: str, spec: DocSpec) -> bool:
    low = title.lower().replace("ʻ", "'").replace("‘", "'").replace("’", "'")
    return all(re.search(p, low) for p in spec.title_must)


def resolve(spec: DocSpec) -> tuple[LexDoc | None, list[dict]]:
    """Hujjatni topadi va tasdiqlaydi. Qaytaradi: (hujjat yoki None, tekshirilgan nomzodlar jurnali)."""
    log: list[dict] = []
    candidates: list[str] = []
    if spec.known_id:
        candidates.append(spec.known_id)
    for q in spec.queries:
        try:
            for lid, title in search(q):
                if _title_ok(title, spec) and lid not in candidates:
                    candidates.append(lid)
        except Exception as exc:  # noqa: BLE001
            log.append({"query": q, "error": str(exc)[:200]})
    for lid in candidates[:6]:
        try:
            d = fetch_doc(lid, "uz")
        except Exception as exc:  # noqa: BLE001
            log.append({"id": lid, "error": str(exc)[:200]})
            continue
        ok_title = _title_ok(d.title, spec)
        log.append({"id": lid, "title": d.title, "in_force": d.in_force, "title_ok": ok_title,
                    "number": d.number, "date": d.date})
        if ok_title and d.in_force and d.elements:
            return d, log
    return None, log


def build(specs: list[DocSpec] | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """Qaytaradi: (hujjatlar, bo'laklar, hisobot)."""
    specs = specs or DOC_SPECS
    docs, chunks, report = [], [], []
    for spec in specs:
        d, log = resolve(spec)
        if d is None:
            report.append({"key": spec.key, "topic": spec.topic, "status": "topilmadi/tasdiqlanmadi",
                           "note": spec.note, "log": log})
            continue
        _apply_new_edition_title(d)
        versions = [d]
        ru_status = "yo'q"
        if d.ru_id:
            try:
                ru = fetch_doc(d.ru_id, "ru")
                _apply_new_edition_title(ru)
                if ru.elements:
                    versions.append(ru)
                    ru_status = "yuklandi"
            except Exception as exc:  # noqa: BLE001
                ru_status = f"xato: {str(exc)[:80]}"
        n_chunks = 0
        for v in versions:
            cs = chunk_doc(v, spec)
            for i, c in enumerate(cs):
                anchor = f"#{c['elem_id']}" if c.get("elem_id") else ""
                chunks.append({
                    "chunk_id": f"{spec.key}:{v.lang}:{i}",
                    "doc_key": spec.key,
                    "topic": spec.topic,
                    "lex_id": v.lex_id,
                    "lang": v.lang,
                    "doc_title": v.title,
                    "doc_number": d.number,
                    "doc_date": d.date,
                    "act_form": v.act_form or d.act_form,
                    "article": c["article"],
                    "article_num": c["article_num"],
                    "article_title": c.get("article_title"),
                    "chapter": c.get("chapter"),
                    "annex": c.get("annex"),
                    "part": c.get("part", 1),
                    "text": c["text"],
                    "url": v.url + anchor,
                    "source": "lex.uz",
                    "fetched_at": v.fetched_at,
                })
                n_chunks += 1
        docs.append({
            "doc_key": spec.key, "topic": spec.topic, "lex_id": d.lex_id, "ru_id": d.ru_id,
            "title": d.title, "act_form": d.act_form, "number": d.number, "date": d.date,
            "entry_into_force": d.entry_into_force, "in_force": d.in_force,
            "url": d.url, "url_ru": doc_url(d.ru_id, "ru") if d.ru_id else None,
            "source": "lex.uz", "fetched_at": d.fetched_at, "note": spec.note,
        })
        report.append({"key": spec.key, "topic": spec.topic, "status": "tasdiqlandi", "lex_id": d.lex_id,
                       "title": d.title, "number": d.number, "date": d.date, "in_force": d.in_force,
                       "ru": ru_status, "chunks": n_chunks, "log": log})
    return docs, chunks, report


if __name__ == "__main__":
    _docs, _chunks, rep = build()
    for r in rep:
        r = dict(r)
        r.pop("log", None)
        print(json.dumps(r, ensure_ascii=False))
    print("chunks:", len(_chunks))
