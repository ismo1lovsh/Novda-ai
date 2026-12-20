"""Grounding tekshiruvi: javobdagi har bir raqam, sana, modda/band va qo'shtirnoqdagi nom faktlarda bo'lishi shart.

Faktlarda yo'q raqam (masalan, o'ylab topilgan narx) — xato. Xato topilsa javob bir marta qayta yoziladi,
yana xato bo'lsa — shablon (jadval) javob beriladi.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

# "14 560", "20 092,80", "1,81", "2.19", "575 900", "4,4 mln", "10%"
NUM_RE = re.compile(
    r"(?<![\w/])(\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(\s*(?:mln|million|млн|mlrd|млрд|ming|тыс\.?|ming so.m))?",
    re.I,
)
DATE_RE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
LABEL_RE = re.compile(r"\b(\d+)\s*-\s*(modda|band|ilova|bob|qism)\b|\b(стать[яиюей]|пункт\w*|приложени\w*|глав\w*)\s*(?:№\s*)?(\d+)", re.I)
QUOTED_RE = re.compile(r"«([^»]{3,200})»|“([^”]{3,200})”|\"([^\"]{3,200})\"")
WORD_RE = re.compile(r"[^\W\d_][\w'’ʻ`\-]{3,}", re.U)
MULT = {"mln": 1e6, "million": 1e6, "млн": 1e6, "mlrd": 1e9, "млрд": 1e9, "ming": 1e3, "тыс": 1e3, "тыс.": 1e3}


def parse_numbers(text: str, with_pos: bool = False) -> list:
    out = []
    t = DATE_RE.sub(lambda m: " " * len(m.group(0)), text)  # sanalar alohida tekshiriladi (o'rinlar saqlanadi)
    for m in NUM_RE.finditer(t):
        raw = m.group(1)
        s = re.sub(r"[   ]", "", raw)
        # "1,81" / "20092,80" -> nuqta; "1.234" (minglik nuqta) holati kam, o'nlik deb olamiz
        s = s.replace(",", ".")
        try:
            v = float(s)
        except ValueError:
            continue
        mult = (m.group(2) or "").strip().lower()
        for k, f in MULT.items():
            if mult.startswith(k):
                v *= f
                break
        out.append((raw + (m.group(2) or ""), v, m.start()) if with_pos else (raw + (m.group(2) or ""), v))
    return out


def _variants(v: float) -> set[float]:
    """Fakt raqamining ruxsat etilgan ko'rinishlari (yaxlitlash)."""
    out = {round(v, 2)}
    out.add(round(v, 1))
    out.add(float(round(v)))
    if abs(v) >= 1e5:
        out.add(round(v / 1e3) * 1e3)
        out.add(round(v / 1e6, 1) * 1e6)
        out.add(round(v / 1e6, 2) * 1e6)
    return out


@dataclass
class GroundSet:
    numbers: set[float] = field(default_factory=set)
    labels: set[str] = field(default_factory=set)
    dates: set[str] = field(default_factory=set)
    names: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    _keys: set[str] | None = field(default=None, repr=False)

    @classmethod
    def from_facts(cls, facts) -> "GroundSet":
        g = cls()
        g.add_facts(facts)
        return g

    def add_facts(self, facts) -> None:
        for f in facts:
            self.add_text(f.text, labels=f.labels)
            for v in f.numbers:
                try:
                    self.numbers |= _variants(float(v))
                except (TypeError, ValueError):
                    continue
            self.names.extend(n for n in f.names if n)

    def add_text(self, text: str | None, labels: list[str] | None = None) -> None:
        """Matndagi raqam, sana, modda/band va iqtiboslarni "ma'lum" deb qo'shadi.

        Faktlardan tashqari foydalanuvchining o'z xabarlari va suhbat tarixi ham shu yerga qo'shiladi:
        foydalanuvchi aytgan "40 m²" yoki "5 000 000 so'm ijara"ni takrorlash to'qima emas.
        """
        if not text:
            return
        self.texts.append(text)
        self._keys = None
        for _raw, v in parse_numbers(text):
            self.numbers |= _variants(v)
        for m in DATE_RE.finditer(text):
            self.dates.add(f"{int(m.group(1)):02d}.{int(m.group(2)):02d}.{m.group(3)}")
            self.numbers.add(float(m.group(3)))
        for lab in (labels or []) + [text]:
            for m in LABEL_RE.finditer(lab):
                self.labels.add(_label_key(m))

    def word_keys(self) -> set[str]:
        """Faktlar va suhbatdagi so'zlarning fonetik kalitlari (dori nomi tekshiruvi uchun)."""
        if getattr(self, "_keys", None) is None:
            from app.textnorm import translit_key
            keys: set[str] = set()
            for t in self.texts + self.names:
                for w in WORD_RE.findall(t or ""):
                    k = translit_key(w)
                    if k:
                        keys.add(k)
                        keys.update(k.split())
            self._keys = keys
        return self._keys


def _label_key(m: re.Match) -> str:
    if m.group(1):
        return f"{int(m.group(1))}-{m.group(2).lower()}"
    word = m.group(3).lower()
    kind = "modda" if word.startswith("стат") else "band" if word.startswith("пункт") else \
        "ilova" if word.startswith("прил") else "bob"
    return f"{int(m.group(4))}-{kind}"


class DrugNameGuard:
    """Javobda bazadagi dori nomi tilga olinsa, u faktlarda yoki suhbatda bo'lishi shart.

    Oddiy so'zlar bilan to'qnashmasligi uchun (masalan, savdo nomi "Shifo" bo'lishi mumkin) qonun matnlari
    va joy nomlarida uchraydigan so'zlar istisno qilinadi.
    """

    def __init__(self, drug_keys: set[str], common_words: set[str]):
        self.keys = {k for k in drug_keys if len(k) >= 5 and " " not in k and not k.isdigit()} - common_words

    @classmethod
    def from_engine(cls, drugs, law_chunks, districts) -> "DrugNameGuard":
        from app.textnorm import translit_key
        keys: set[str] = set()
        for k in list(drugs.trade_keys) + list(drugs.mnn_keys):
            keys.update(k.split()[:1])
        common: set[str] = set()
        texts = list(law_chunks["text"].dropna()) + list(districts["district"].dropna()) + list(districts["region"].dropna())
        for t in texts:
            for w in WORD_RE.findall(t):
                common.add(translit_key(w))
        return cls(keys, common)

    def check(self, text: str, g: GroundSet) -> list[str]:
        from app.textnorm import translit_key
        known = g.word_keys()
        out = []
        for w in WORD_RE.findall(text):
            k = translit_key(w)
            if k in self.keys and k not in known:
                out.append(f"dori nomi faktlarda yo'q: {w}")
        return out


def check(text: str, g: GroundSet, names: DrugNameGuard | None = None) -> list[str]:
    """Xatolar ro'yxati (bo'sh bo'lsa — javob faktlarga mos).

    Tekshiriladi: raqamlar (narx, soni, foiz), sanalar, modda/band/ilova raqamlari, «» ichidagi iqtibos va
    nomlar, bazadagi dori nomlari. Oddiy suhbat gaplari (salom, savol, maslahat) tekshiruvga tushmaydi.
    """
    problems: list[str] = []
    body = re.sub(r"\[[A-Z]\d+\]", " ", text)  # [F1] belgilar
    for m in DATE_RE.finditer(body):
        d = f"{int(m.group(1)):02d}.{int(m.group(2)):02d}.{m.group(3)}"
        if d not in g.dates:
            problems.append(f"sana faktlarda yo'q: {d}")
    for m in LABEL_RE.finditer(body):
        k = _label_key(m)
        if k not in g.labels:
            problems.append(f"modda/band faktlarda yo'q: {m.group(0)}")
    for raw, v, idx in parse_numbers(body, with_pos=True):
        # ro'yxat raqamlari ("1." satr boshida) va kichik tartib so'zlari
        if v in g.numbers or round(v, 2) in g.numbers:
            continue
        line_start = body.rfind("\n", 0, idx) + 1
        if body[line_start:idx].strip() in ("", "-", "*") and re.match(r"\d+[.)]\s", body[idx:idx + len(raw) + 2]):
            continue
        if v in (0.0, 1.0) and not re.search(r"\d", raw[1:]):
            continue  # "1 ta", "0" kabi neytral
        problems.append(f"raqam faktlarda yo'q: {raw}")
    for m in QUOTED_RE.finditer(body):
        q = (m.group(1) or m.group(2) or m.group(3)).strip().rstrip("….")
        if len(q) < 4:
            continue
        ok = any(fuzz.partial_ratio(q.lower(), t.lower()) >= 90 for t in g.texts) or \
            any(fuzz.ratio(q.lower(), n.lower()) >= 85 for n in g.names)
        if not ok:
            problems.append(f"iqtibos/nom faktlarda yo'q: «{q[:60]}»")
    if names is not None:
        problems.extend(names.check(body, g))
    return problems


SENT_END = re.compile(r"(?<!\d)[.!?…](?=\s|$)|\n")


def split_ready(buffer: str) -> tuple[list[str], str]:
    """Oqimdagi matndan tugagan gaplarni ajratadi (o'nlik nuqtalar va qisqartmalarni buzmasdan)."""
    out = []
    last = 0
    for m in SENT_END.finditer(buffer):
        end = m.end()
        # «...» ichida bo'lsa kutamiz
        seg = buffer[last:end]
        if seg.count("«") > seg.count("»") or seg.count("“") > seg.count("”"):
            continue
        out.append(seg)
        last = end
    return out, buffer[last:]
