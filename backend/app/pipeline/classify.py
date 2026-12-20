"""Savol turini aniqlash (qoidalar asosida, uz lotin/kirill va ru).

Turlar:
  price      — dori narxi, analog, ishlab chiqaruvchi, ro'yxat raqami
  law        — qonunchilik (litsenziya, talablar, bojxona, soliq, imtiyoz, jarima, ro'yxatdan o'tkazish...)
  location   — joy tanlash, dorixonalar soni, aholi, raqobat
  cost       — ochilish xarajatlari kalkulyatori
  medical    — tibbiy maslahat (javob berilmaydi)
  other_biz  — dorixonadan boshqa biznes (uzr shabloni)
  greeting   — salom / nima qila olasan
  unknown    — tushunarsiz yoki bazada yo'q mavzu
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.textnorm import basic, detect_lang, has_cyrillic, uz_cyr_to_lat


def _norm(text: str) -> str:
    s = basic(text)
    if has_cyrillic(s) and re.search(r"[ўқғҳ]", s):
        s = basic(uz_cyr_to_lat(s))
    return re.sub(r"['’ʻ`‘]", "", s)


def _has(pattern: str, s: str) -> bool:
    return re.search(pattern, s, re.I) is not None


MEDICAL = (
    r"(nima ichsam|qanday davola|davolash kerak|davolanish|qaysi dori yordam|qaysi dori yaxshi|qaysi dorini ich|"
    r"necha mahal|necha marta ich|dozasi qancha|dozasini|qanday ichiladi|kasal bo|ogriyapti|ogriyap|isitma chiqd|"
    r"ichish kerak|qancha miqdorda|miqdorda ich|qabul qilish kerak|ichsa bo.ladimi|ichsam bo|"
    r"bolamga|homilador|tashxis|simptom|retseptsiz ichsa|nojo.ya ta.sir|yon ta.sir|"
    r"что (мне )?(пить|принять|выпить)|как лечить|чем лечить|дозировк|сколько раз в день|болит|температур\w* у|"
    r"можно ли (принимать|пить)|побочн\w* эффект|диагноз|симптом|беременн|ребенку дать|посоветуйте (лекарство|препарат))"
)
OTHER_BIZ = (
    r"(restoran|kafe|kafesi|choyxona|oshxona|fastfud|do.kon och|magazin|supermarket|sartarosh|go.zallik saloni|"
    r"avtomoyka|avtoservis|qurilish firmasi|mehmonxona|o.quv markaz|bog.cha|nonvoyxona|tikuvchilik|fermer|"
    r"ресторан|кафе|магазин|парикмахер|салон красоты|автомойк|автосервис|гостиниц|пекарн|ферм|строительн\w* фирм|"
    r"учебн\w* центр|детск\w* сад|it.kompaniya|айти.компани)"
)
PHARMA_CONTEXT = r"(dorixona|apteka|аптек|farmats|фармац|dori|лекарств|provizor|провизор)"
PRICE = (
    r"(narx|necha pul|qancha tur|qanchadan|arzon|qimmat|ulgurji|chakana|referent|chegaraviy|analog|muqobil|o.rnini bos|"
    r"ishlab chiqar|ro.yxat raqam|цен|стоим|сколько стоит|почем|дешев|дорог|оптов|рознич|аналог|замен|производител|"
    r"регистрационн\w* номер|DV/)"
)
LAW = (
    r"(litsenz|qonun|modda|nizom|qaror|farmon|talab|ruxsat|bojxona|soliq|imtiyoz|jarima|javobgarlik|sertifikat|"
    r"ro.yxatdan o.tkaz|davlat boji|yig.im|bhm|bazaviy hisoblash|huquq|majburiyat|tekshiruv|tartib|qayd etil|"
    r"belgilan|rasmiylashtir|amal qilish muddat|порядок|как регистрир|как устанавлива|срок действия|"
    r"лиценз|закон|стать[яи]|положени|постановлени|указ|требован|разрешени|таможн|налог|льгот|штраф|ответственн|"
    r"сертифик|регистрац|пошлин|сбор|базов\w* расчетн|прав[ао]|обязанност|проверк)"
)
LOCATION = (
    r"(joy tanla|qayerda och|qaysi joy|qayerga|joylash|tumanida|tumanda|shahrida|viloyatida|mahalla|mfy|"
    r"nechta dorixona|dorixonalar soni|raqobat|aholi|zichlik|ochsam bo|ochish mumkinmi|ochsa bo|xarita|"
    r"shifoxona|poliklinika|yaqin(ida)?|atrofida|500 ?m|1 ?km|"
    r"где открыть|в каком районе|районе|город[ае]|сколько аптек|конкурен|населени|плотност|карт[аеу]|"
    r"больниц|поликлиник|рядом|поблизости)"
)
COST = (
    r"(xarajat|hisobla|kalkulyator|qancha pul kerak|qancha mablag|sarmoya|investitsiya|byudjet|budjet|ochish uchun qancha|"
    r"oylik xarajat|ijara|ta.mir|расход|посчита|рассчита|калькулятор|сколько (нужно )?денег|инвестиц|бюджет|аренд|ремонт)"
)
LOCATION_EXTRA = (
    r"(zichlig|tumanim|shahrim|viloyatim|hududim|mahallam|mening tuman|bizning tuman|"
    r"мо[её]м район|моем город|нашем район|плотность)"
)
# Salomlashish: "assalomu alaykum / aleykum / aleykum", "salom", "va alaykum" va h.k. (qisqa xabarlar)
GREETING_WORDS = (
    r"(as+alom\w*\s*(alaykum|aleykum|alaykim|aleykim|aleykum)?|salom\w*|va\s*alaykum\w*|alaykum|aleykum|"
    r"hayrli (kun|tong|kech)|xayrli (kun|tong|kech)|yaxshimisiz|qalaysiz|привет\w*|здравствуй\w*|добр\w* (день|утро|вечер)|"
    r"салом\w*|ассалом\w*|hello|hi|hey)"
)
GREETING = r"^\s*" + GREETING_WORDS + r"([\s,!.?]+(" + GREETING_WORDS + r"|aka|opa|do.?stim|novda|bot))*[\s!.,?)]*$"
THANKS = r"^\s*(katta\s+)?(rahmat|raxmat|tashakkur|minnatdorman|спасибо|благодарю|thanks|thank you)\b.{0,40}$"
HELP = r"(nima qila olasan|nimalar qila olasan|yordam ber|qanday yordam|что ты умеешь|чем можешь помочь|помоги)"
# "Dorixona ochmoqchiman", "apteka ochaman", "хочу открыть аптеку" — suhbatni boshlash
START = (
    r"((dorixona|apteka|аптек)\w*\s+(och\w*|ochish\w*)|och(moqchi|aman|sam)\w*\s+(dorixona|apteka)|"
    r"(открыть|открою|открываю)\s+аптек|аптек\w*\s+открыть|хочу\s+открыть)"
)


@dataclass
class Intent:
    kind: str
    lang: str
    flags: set[str] = field(default_factory=set)
    scores: dict = field(default_factory=dict)


def classify(text: str, drug_found: bool = False, district_found: bool = False) -> Intent:
    lang = detect_lang(text)
    s = _norm(text)
    raw = (text or "").lower()
    flags: set[str] = set()

    if _has(GREETING, s) or _has(GREETING, raw) or (len(s) < 40 and _has(HELP, s)):
        return Intent("greeting", lang)
    if _has(THANKS, s) or _has(THANKS, raw):
        return Intent("thanks", lang)

    medical = _has(MEDICAL, s) or _has(MEDICAL, raw)
    price = _has(PRICE, s) or _has(PRICE, raw)
    law = _has(LAW, s) or _has(LAW, raw)
    loc = _has(LOCATION, s) or _has(LOCATION, raw) or _has(LOCATION_EXTRA, s) or _has(LOCATION_EXTRA, raw)
    if _has(LOCATION_EXTRA, s) or _has(LOCATION_EXTRA, raw):
        flags.add("my_place" if _has(r"(tumanim|shahrim|viloyatim|hududim|mahallam|mening|bizning|мо[её]м|нашем)", s + " " + raw)
                  else "place")
    cost = _has(COST, s) or _has(COST, raw)
    pharma = _has(PHARMA_CONTEXT, s) or _has(PHARMA_CONTEXT, raw)
    other = _has(OTHER_BIZ, s) or _has(OTHER_BIZ, raw)

    if _has(r"analog|muqobil|o.rnini bos|аналог|замен", s + " " + raw):
        flags.add("analogs")
    if _has(r"ishlab chiqar|производител", s + " " + raw):
        flags.add("manufacturer")
    if _has(r"batafsil|to.liq|chuqur|подробн|полност", s + " " + raw):
        flags.add("deep")

    scores = {"medical": medical, "price": price, "law": law, "loc": loc, "cost": cost, "pharma": pharma,
              "other": other, "drug": drug_found, "district": district_found}

    # 1) tibbiy maslahat — narx so'ralmagan bo'lsa, rad etamiz
    if medical and not (price and drug_found and not _has(r"qaysi dori|какое лекарство|что (мне )?(пить|принять)", s + raw)):
        return Intent("medical", lang, flags, scores)
    # 2) boshqa biznes (dorixona konteksti bo'lmasa)
    if other and not pharma:
        return Intent("other_biz", lang, flags, scores)
    # 3) xarajat kalkulyatori
    if cost and (pharma or district_found or not (price or law)) and not (drug_found and price and not pharma):
        return Intent("cost", lang, flags, scores)
    # 4) narx
    if drug_found and (price or not (law or loc)):
        return Intent("price", lang, flags, scores)
    if price and not law and not loc and not other:
        return Intent("price", lang, flags | {"no_drug"}, scores)
    # 5) joy
    if district_found and (loc or pharma) and not (law and not loc):
        return Intent("location", lang, flags, scores)
    if loc and (pharma or "my_place" in flags or "place" in flags) and not law:
        return Intent("location", lang, flags, scores)
    # 5.1) "dorixona ochmoqchiman" — suhbatni boshlash (aniqlashtiruvchi savollar bilan)
    if (_has(START, s) or _has(START, raw)) and not (law or cost or price):
        return Intent("start", lang, flags, scores)
    # 6) qonun
    if law:
        return Intent("law", lang, flags, scores)
    if district_found:
        return Intent("location", lang, flags, scores)
    if pharma:
        return Intent("unknown", lang, flags | {"pharma"}, scores)
    # dorixonaga aloqasi yo'q savol (ob-havo, sport, ...) — xushmuomala uzr shabloni
    return Intent("other_biz", lang, flags | ({"off_topic"} if not other else set()), scores)
