"""Matnni normallashtirish: transliteratsiya (kirill <-> lotin), joy va dori nomlari kaliti.

Asosiy g'oya: har qanday yozuvdagi nomni bitta "fonetik kalit"ga keltiramiz.
    "metformin", "Метформин", "METFORMIN"      -> "metformin"
    "paratsetamol", "парацетамол", "Paracetamol" -> "paracetamol"
Keyin rapidfuzz bilan xato yozilganlarni ham topamiz.
"""
from __future__ import annotations

import re
import unicodedata

# Barcha "apostrof"ga o'xshash belgilar (o', g', ‘ ’ ʻ ʼ ` ´ va h.k.)
APOSTROPHES = "'`´‘’ʻʼʹ′‛ꞌʼʻ‘’�"
_APOS_RE = re.compile("[" + re.escape(APOSTROPHES) + "]")
QUOTES = "\"«»„“”‟❝❞〝〞＂"
_QUOTE_RE = re.compile("[" + re.escape(QUOTES) + "]")

# Rus va o'zbek kirill -> lotin (qidiruv kaliti uchun, rasmiy imlo emas)
CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "j",
    "з": "z", "и": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "iu",
    "я": "ia", "ў": "o", "қ": "k", "ғ": "g", "ҳ": "h", "є": "e", "і": "i", "ї": "i",
}

# O'zbek kirill -> o'zbek lotin (rasmiy imloga yaqin; matn ko'rsatish va joy nomlari uchun)
UZ_CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}

CYRILLIC_RE = re.compile("[Ѐ-ӿ]")


def has_cyrillic(s: str) -> bool:
    return bool(CYRILLIC_RE.search(s or ""))


def uz_cyr_to_lat(s: str) -> str:
    out = []
    for ch in s:
        low = ch.lower()
        if low in UZ_CYR2LAT:
            rep = UZ_CYR2LAT[low]
            out.append(rep.capitalize() if ch != low and rep else rep)
        else:
            out.append(ch)
    return "".join(out)


def _fold_latin(s: str) -> str:
    """Lotin diakritikalarini olib tashlash (ó->o, ǵ->g, ı->i); kirill harflariga tegmaydi."""
    out = []
    for ch in s:
        o = ord(ch)
        if 0x80 <= o < 0x250:
            if ch in "ıİ":
                out.append("i")
                continue
            dec = unicodedata.normalize("NFKD", ch)
            base = "".join(c for c in dec if c.isascii())
            out.append(base or ch)
        else:
            out.append(ch)
    return "".join(out)


def basic(s: str | None) -> str:
    """Kichik harf, NFKC, apostrof/qo'shtirnoqlarni birxillashtirish, ortiqcha bo'shliqlar."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    s = _fold_latin(s)
    s = _QUOTE_RE.sub(" ", s)
    s = _APOS_RE.sub("'", s)
    s = s.lower().replace("ё", "е")
    return re.sub(r"\s+", " ", s).strip()


def _latin_rules(s: str) -> str:
    """Faqat lotin harflariga qo'llanadigan fonetik qoidalar (inglizcha/o'zbekcha yozuvlarni yaqinlashtirish)."""
    s = re.sub(r"ph", "f", s)
    s = re.sub(r"th", "t", s)
    s = re.sub(r"ch(?=[lr])", "h", s)          # chlor- -> hlor- (хлор)
    s = re.sub(r"c(?=[eiy])", "C", s)           # c (e,i,y oldidan) = ц
    s = re.sub(r"ck", "k", s)
    s = re.sub(r"c(?!h)", "k", s)               # qolgan c = k
    s = s.replace("C", "c")
    s = re.sub(r"ts", "c", s)                   # o'zbekcha ts = ц
    s = re.sub(r"\bx", "h", s)                  # o'zbekcha x (so'z boshida) = х
    s = re.sub(r"x", "ks", s)                   # inglizcha x = кс
    s = s.replace("q", "k").replace("w", "v").replace("y", "i")
    return s


def translit_key(s: str | None) -> str:
    """Dori/nom qidiruvi uchun fonetik kalit (lotin, apostrofsiz, takror harflarsiz)."""
    s = basic(s)
    if not s:
        return ""
    s = s.replace("'", "")
    s = _latin_rules(s)
    s = "".join(CYR2LAT.get(ch, ch) for ch in s)
    s = s.replace("y", "i")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"(.)\1+", r"\1", s)             # takror harflar: ll -> l
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- joy nomlari

REGION_ALIASES = {
    "andijon": "Andijon", "buxoro": "Buxoro", "fargona": "Farg'ona", "jizzax": "Jizzax",
    "namangan": "Namangan", "navoiy": "Navoiy", "qashqadaryo": "Qashqadaryo",
    "qoraqalpogiston": "Qoraqalpog'iston", "samarqand": "Samarqand", "sirdaryo": "Sirdaryo",
    "surxondaryo": "Surxondaryo", "toshkent shahri": "Toshkent shahri",
    "toshkent viloyati": "Toshkent viloyati", "xorazm": "Xorazm",
}

REGION_DISPLAY_RU = {
    "Andijon": "Андижанская область", "Buxoro": "Бухарская область",
    "Farg'ona": "Ферганская область", "Jizzax": "Джизакская область",
    "Namangan": "Наманганская область", "Navoiy": "Навоийская область",
    "Qashqadaryo": "Кашкадарьинская область", "Qoraqalpog'iston": "Республика Каракалпакстан",
    "Samarqand": "Самаркандская область", "Sirdaryo": "Сырдарьинская область",
    "Surxondaryo": "Сурхандарьинская область", "Toshkent shahri": "город Ташкент",
    "Toshkent viloyati": "Ташкентская область", "Xorazm": "Хорезмская область",
}


def _strip_apos(s: str) -> str:
    return s.replace("'", "")


def place_base(s: str | None) -> tuple[str, str]:
    """Tuman/shahar nomidan (asos, tur) juftini qaytaradi.

    "Kattaqo'rg'on shahri" -> ("kattaqorgon", "shahar")
    "Urgut"                 -> ("urgut", "tuman")
    "Bo‘ston tumani"        -> ("boston", "tuman")
    """
    s = basic(s)
    if has_cyrillic(s):
        s = basic(uz_cyr_to_lat(s))
    s = re.sub(r"([a-z'])(shahri|tumani)\b", r"\1 \2", s)  # "Yangiyo'lshahri" (siat imlosi)
    kind = "tuman"
    if re.search(r"\b(shahri|shahar|sh\.|city|город|шаҳри)\b", s) or s.endswith(" sh"):
        kind = "shahar"
    s = re.sub(
        r"\b(tumani|tuman|t\.|shahri|shahar|sh\.|district|city|район|туман[и]?|шаҳри|город|"
        r"viloyati|viloyat|respublikasi|respublika|area)\b",
        " ",
        s,
    )
    s = _strip_apos(s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return DISTRICT_ALIASES.get(s, s), kind


# Manbalar orasidagi rasmiy nom farqlari (eski/yangi nom yoki imlo): ro'yxatdagi -> siat/OSM
DISTRICT_ALIASES = {
    "xavast": "xovos",
    "sirgali": "sergeli",  # Toshkent shahri: rasmiy nomi Sirg'ali, OSM'da eski Sergeli
}


def place_key(s: str | None) -> str:
    base, kind = place_base(s)
    return f"{base}|{kind}"


def region_key(s: str | None) -> str:
    """Viloyat nomini standart ko'rinishga keltiradi ("Andijon viloyati" -> "Andijon")."""
    b = basic(s)
    if has_cyrillic(b):
        b = basic(uz_cyr_to_lat(b))
    b = _strip_apos(b)
    if "toshkent" in b or "tashkent" in b:
        if re.search(r"\b(shahri|shahar|sh|city|shahr)\b", b):
            return "Toshkent shahri"
        return "Toshkent viloyati"
    b = re.sub(r"\b(viloyati|viloyat|respublikasi|respublika|region|oblast)\b", " ", b)
    b = re.sub(r"[^a-z ]+", " ", b)
    b = re.sub(r"\s+", " ", b).strip()
    for k, v in REGION_ALIASES.items():
        if b.startswith(k) or k.startswith(b) and len(b) >= 5:
            return v
    return s or ""


# ---------------------------------------------------------- dorixona nomlari

_LEGAL_FORMS = (
    r"mchj|xk|ok|aj|qk|mas'uliyati cheklangan jamiyati|xususiy korxona|oilaviy korxona|"
    r"ooo|ооо|мчж|хк|чп|ип|llc|ltd|ск|ok\.|xk\.|mchj\.|"
    r"dorixona(si)?|apteka|аптека|pharm(a|acy)?|farm(a|atsiya)?"
)
_LEGAL_RE = re.compile(rf"\b({_LEGAL_FORMS})\b")


def pharmacy_name_key(s: str | None, keep_farm: bool = False) -> str:
    """Dorixona nomini moslashtirish uchun kalit: qo'shtirnoq, MChJ, XK va h.k. olib tashlanadi."""
    s = basic(s)
    if has_cyrillic(s):
        s = basic(uz_cyr_to_lat(s))
    s = _strip_apos(s)
    if keep_farm:
        s = re.sub(r"\b(mchj|xk|ok|aj|qk|ooo|llc|ltd)\b", " ", s)
    else:
        s = _LEGAL_RE.sub(" ", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def pretty_pharmacy_name(s: str | None) -> str:
    """Ko'rsatish uchun: qo'shtirnoqlarni «» ga keltiradi, bo'shliqlarni tozalaydi."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).replace("�", " ")
    s = _QUOTE_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    m = re.match(r"^(.*?)\s*(MChJ|MCHJ|Mchj|XK|OK|AJ|QK)\.?$", s)
    if m and m.group(1).strip():
        return f"«{m.group(1).strip()}» {m.group(2)}"
    return s


def clean_display(s: str | None) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).replace("�", "'")
    s = re.sub("[" + re.escape(APOSTROPHES) + "]", "'", s)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------- raqamlar

_NUM_SPACES = re.compile(r"[\s  ]")


def parse_number(v) -> float | None:
    """ "14 560" -> 14560.0, "20 092.80" -> 20092.8, "1,5" -> 1.5, "" -> None """
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if v != v else float(v)  # NaN tekshiruvi
    s = _NUM_SPACES.sub("", str(v)).strip()
    if not s or s in {"-", "—", "nan", "None"}:
        return None
    if s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    elif "," in s and "." in s:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def detect_lang(text: str) -> str:
    """Savol tilini aniqlash: 'ru' yoki 'uz'. O'zbek kirill yozuvi ham 'uz'."""
    t = text or ""
    cyr = len(CYRILLIC_RE.findall(t))
    lat = len(re.findall(r"[A-Za-z]", t))
    if cyr > lat:
        if re.search(r"[ўқғҳЎҚҒҲ]", t):
            return "uz"
        low = t.lower()
        uz_cyr_words = ("қанча", "нарх", "дорихона", "очиш", "керак", "бўлади", "тумани", "учун", "қандай", "ҳужжат")
        if any(w in low for w in uz_cyr_words):
            return "uz"
        return "ru"
    return "uz"
