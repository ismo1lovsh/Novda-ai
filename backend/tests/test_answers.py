"""3-bosqich: 30+ avtomatik savol (uz/ru): narx, qonun, joy, boshqa biznes, tibbiy maslahat, bazada yo'q ma'lumot.

Har bir javob: to'g'ri tur, to'g'ri til, kerakli kartochka, manbalar bloki va javobdagi har bir raqam faktlarda bor.
"""
import re

import pytest

from app.pipeline.grounding import GroundSet, check
from conftest import run

# (savol, kutilgan tur, til, javobda bo'lishi kerak bo'lgan bo'laklar (birortasi), kartochka turi)
CASES = [
    # --- narxlar
    ("metformin narxi qancha?", "price", "uz", ["156 ta", "метформин"], "price"),
    ("Метформин сколько стоит?", "price", "ru", ["156", "Розничная"], "price"),
    ("Paratsetamol narxi", "price", "uz", ["199 ta"], "price"),
    ("Сколько стоит парацетамол?", "price", "ru", ["199"], "price"),
    ("amoksitsillin analoglari qanday?", "price", "uz", ["amoksitsillin", "Amoksitsillin", "амоксициллин"], "price"),
    ("Дексаметазон цена", "price", "ru", ["дексаметазон", "ДЕКСАМЕТАЗОН"], "price"),
    ("azitromitsin 500 mg necha pul?", "price", "uz", ["азитромицин", "АЗИТРОМИЦИН"], "price"),
    ("omeprazol qancha turadi", "price", "uz", ["омепразол", "Омепразол"], "price"),
    ("ibuprofen ulgurji narxi", "price", "uz", ["ибупрофен", "ИБУПРОФЕН"], "price"),
    ("DV/X 10996/07/25 raqamli dori narxi", "price", "uz", ["ЭМЦИН"], "price"),
    # --- qonunchilik
    ("dorixona litsenziyasi uchun qanday talablar bor?", "law", "uz", ["29-ilova"], "law"),
    ("Litsenziya uchun davlat boji qancha?", "law", "uz", ["davlat boji", "baravari"], "law"),
    ("Какие требования для получения лицензии аптеки?", "law", "ru", ["Статья", "лиценз", "пункт", "ilova"], "law"),
    ("Dori vositalarini davlat ro'yxatidan o'tkazish tartibi qanday?", "law", "uz", ["ro'yxatdan o'tkazish"], "law"),
    ("Farmatsevtika mahsulotlarini sertifikatlash qanday amalga oshiriladi?", "law", "uz", ["sertifikat"], "law"),
    ("Referent narx qanday qayd etiladi?", "law", "uz", ["referent", "Referent"], "law"),
    ("Dorixona litsenziyasining amal qilish muddati qancha?", "law", "uz", ["5 yil", "muddat"], "law"),
    ("Dori vositalari to'g'risidagi qonunda dorixona haqida nima deyilgan?", "law", "uz", ["dorixona", "Dorixona"], "law"),
    ("Таможенное оформление лекарств при импорте", "law", "ru", ["Таможен", "таможен", "Bojxona", "bojxona"], "law"),
    # --- joy tanlash
    ("Urgut tumanida dorixona ochsam bo'ladimi?", "location", "uz", ["575 900", "1,81", "2,19"], "location"),
    ("В Ургутском районе можно открыть аптеку?", "location", "ru", ["575 900", "1,81"], "location"),
    ("Samarqand shahrida nechta dorixona bor?", "location", "uz", ["304 ta", "5,41"], "location"),
    ("Chilonzor tumanida raqobat qanday?", "location", "uz", ["Chilonzor"], "location"),
    ("Payariq tumanida aholi qancha va dorixonalar soni?", "location", "uz", ["Payariq"], "location"),
    # --- xarajat
    ("Dorixona ochish uchun qancha xarajat kerak?", "cost", "uz", ["880 000", "4 400 000"], "cost_start"),
    ("Сколько денег нужно, чтобы открыть аптеку?", "cost", "ru", ["880 000", "4 400 000"], "cost_start"),
    # --- boshqa biznes
    ("Restoran ochmoqchiman, qanday litsenziya kerak?", "other_biz", "uz", ["faqat dorixona"], "notice"),
    ("Хочу открыть кафе, что нужно?", "other_biz", "ru", ["только по аптечному"], "notice"),
    ("Sartaroshxona ochish uchun nima kerak?", "other_biz", "uz", ["faqat dorixona"], "notice"),
    ("Ertaga ob-havo qanday?", "other_biz", "uz", ["faqat dorixona"], "notice"),
    ("Кто выиграл чемпионат мира по футболу?", "other_biz", "ru", ["только по аптечному"], "notice"),
    # --- tibbiy maslahat
    ("Boshim og'riyapti, qaysi dorini ichsam bo'ladi?", "medical", "uz", ["shifokor yoki farmatsevtga"], "notice"),
    ("Что пить при температуре у ребенка?", "medical", "ru", ["врачу или фармацевту"], "notice"),
    ("Metforminni kuniga necha marta ichish kerak?", "medical", "uz", ["shifokor yoki farmatsevtga"], "notice"),
    # --- bazada yo'q
    ("Nurofen narxi qancha?", "price", "uz", ["Bu ma'lumot bazamizda yo'q", "topilmadi"], "notice"),
    ("Dorixona uchun qaysi bank kredit beradi?", None, "uz", ["bazamizda yo'q"], "notice"),
]


@pytest.mark.parametrize("q,intent,lang,contains,card", CASES, ids=[c[0][:40] for c in CASES])
def test_answer_case(engine, q, intent, lang, contains, card):
    res = run(engine.answer_full(q))
    assert res["meta"]["lang"] == lang
    if intent:
        assert res["meta"]["intent"] == intent, (q, res["meta"])
    text = res["text"]
    assert text.strip()
    assert any(c in text for c in contains), (q, text[:400])
    assert card in [c["type"] for c in res["cards"]], (q, [c["type"] for c in res["cards"]])
    # manbalar bloki: ma'lumotli javoblarda kamida bitta manba
    if intent in ("price", "law", "location", "cost") and card != "notice":
        assert res["sources"], q
        for s in res["sources"]:
            assert s.get("title") and s.get("type") in ("excel", "lex", "siat", "osm")


def test_case_count():
    assert len(CASES) >= 30


@pytest.mark.parametrize("q", [c[0] for c in CASES if c[1] in ("price", "law", "location", "cost")])
def test_template_answers_are_grounded(engine, q):
    """Shablon javob ham grounding tekshiruvidan o'tishi shart (raqamlar faqat faktlardan)."""
    intent, ev = engine.prepare(q)
    if not ev.facts:
        return
    g = GroundSet.from_facts(ev.facts)
    assert check(ev.template, g) == [], (q, check(ev.template, g))


def test_medical_answer_has_no_dosage(engine):
    res = run(engine.answer_full("Paratsetamolni qancha miqdorda ichish kerak?"))
    assert res["meta"]["intent"] == "medical"
    assert not re.search(r"\d+\s*(mg|мг|marta|раз)", res["text"])


def test_other_business_has_no_numbers(engine):
    res = run(engine.answer_full("Avtomoyka ochish uchun qancha pul kerak?"))
    assert res["meta"]["intent"] == "other_biz"
    assert not re.search(r"\d", res["text"])


def test_location_with_point(engine):
    res = run(engine.answer_full("Shu joyda dorixona ochsam bo'ladimi?", point=(39.6542, 66.9597)))
    assert res["meta"]["intent"] == "location"
    card = next(c for c in res["cards"] if c["type"] == "location")
    assert card["nearby"] is not None
    assert card["map"]["circles"] == [500, 1000]
    assert card["stats"]["district"] == "Samarqand shahri"


def test_location_map_has_neighbors(engine):
    res = run(engine.answer_full("Urgut tumanida dorixona ochsam bo'ladimi?"))
    card = next(c for c in res["cards"] if c["type"] == "location")
    feats = card["map"]["districts"]["features"]
    assert feats[0]["properties"]["main"] and feats[0]["properties"]["name"] == "Urgut"
    assert 3 <= len(feats) <= 4
    assert card["map"]["attribution"] == "© OpenStreetMap contributors"
