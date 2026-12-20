"""Grounding: o'ylab topilgan raqam foydalanuvchiga yetib bormasligi kerak."""
from app.pipeline.answer import Engine
from app.pipeline.grounding import GroundSet, check, parse_numbers, split_ready
from app.pipeline.evidence import Fact
from conftest import FakeWriter, run


def _engine(store, drafts):
    e = Engine.__new__(Engine)
    base = Engine(store, writer=FakeWriter(drafts))
    return base


def test_parse_numbers():
    vals = [v for _r, v in parse_numbers("Narx 14 560 so'm, zichlik 1,81, aholi 575 900 kishi, 4,4 mln so'm")]
    assert 14560 in vals and 1.81 in vals and 575900 in vals and 4400000 in vals


def test_check_detects_invented_number():
    g = GroundSet.from_facts([Fact("F1", "Chakana narx: 4 235,47 so'm", "S1")])
    assert check("Eng arzon narx 4 235,47 so'm.", g) == []
    assert check("Eng arzon narx 3 999 so'm.", g)  # o'ylab topilgan


def test_check_detects_invented_article_and_date():
    g = GroundSet.from_facts([Fact("F1", "Hujjat (21.02.2022), 29-ilova, 7-band: davlat boji", "S1", labels=["29-ilova, 7-band"])])
    assert check("29-ilova, 7-bandga ko'ra (21.02.2022).", g) == []
    assert check("15-moddaga ko'ra.", g)
    assert check("01.01.2023 dan boshlab.", g)


def test_split_ready_keeps_decimals():
    ready, rest = split_ready("Zichlik 1.81 ga teng. Viloyat 2,19")
    assert ready == ["Zichlik 1.81 ga teng."]
    assert rest.strip() == "Viloyat 2,19"


def test_invented_number_never_reaches_user(store):
    bad = "Metformin narxi 1 234 567 so'm."  # bunday raqam faktlarda yo'q
    eng = Engine(store, writer=FakeWriter([bad, bad]))
    res = run(eng.answer_full("metformin narxi qancha?"))
    assert "1 234 567" not in res["text"]
    assert res["done"]["writer"] == "template"
    assert res["done"]["problems"] > 0


def test_bad_sentence_after_good_triggers_reset_and_rewrite(store):
    eng0 = Engine(store, writer=FakeWriter(["x"]))
    _i, ev = eng0.prepare("metformin narxi qancha?")
    good = ev.facts[0].text  # faktning o'zi — albatta to'g'ri
    bad = good + " Bundan tashqari, narx 777 777 so'mgacha oshadi."
    rewrite = good
    eng = Engine(store, writer=FakeWriter([bad, rewrite]))
    events = []

    async def go():
        async for e in eng.answer("metformin narxi qancha?"):
            events.append(e)

    run(go())
    types = [e["type"] for e in events]
    assert "reset" in types
    done = next(e for e in events if e["type"] == "done")
    assert done["writer"] == "claude_rewrite"
    text = ""
    for e in events:
        if e["type"] == "delta":
            text += e["text"]
        if e["type"] == "reset":
            text = ""
    assert "777 777" not in text


def test_good_llm_answer_passes(store):
    eng0 = Engine(store, writer=FakeWriter(["x"]))
    _i, ev = eng0.prepare("Urgut tumanida dorixona ochsam bo'ladimi?")
    draft = ("Urgut tumanida aholi **575 900** kishi, dorixonalar 104 ta — 10 ming aholiga 1,81 ta; "
             "viloyat o'rtachasi 2,19. Raqamlar shuni ko'rsatadi, qaror sizniki.")
    eng = Engine(store, writer=FakeWriter([draft]))
    res = run(eng.answer_full("Urgut tumanida dorixona ochsam bo'ladimi?"))
    assert res["done"]["writer"] == "claude"
    assert "575 900" in res["text"]
