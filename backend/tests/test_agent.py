"""Suhbat agenti: shablon rejimi, soxta Claude bilan vositalar oqimi, grounding, API xatosi, tarix.

Jonli testlar (haqiqiy Claude API) faqat NOVDA_LIVE_TESTS=1 bo'lganda ishlaydi:
    NOVDA_LIVE_TESTS=1 pytest tests/test_agent.py -k live -s
"""
import copy
import os
import re
from types import SimpleNamespace as NS

import httpx
import pytest

from app.pipeline.agent import ChatAgent, ChatRequest, clean_history, collect
from app.pipeline.answer import Profile
from conftest import run

NO_AI = "Hozir AI bilan aloqa yo'q, oddiy rejimda javob beryapman."


# ---------------------------------------------------------------- soxta Anthropic mijozi
class FakeStream:
    def __init__(self, turn: dict):
        self.turn = turn

    async def __aenter__(self):
        if self.turn.get("raise"):
            raise self.turn["raise"]
        return self

    async def __aexit__(self, *exc):
        return False

    async def __aiter__(self):
        text = self.turn.get("text", "")
        for i in range(0, len(text), 9):
            yield NS(type="text", text=text[i:i + 9])
        for name, _inp in self.turn.get("tools", []):
            yield NS(type="content_block_start", content_block=NS(type="tool_use", name=name))

    async def get_final_message(self):
        content = []
        if self.turn.get("text"):
            content.append(NS(type="text", text=self.turn["text"]))
        for i, (name, inp) in enumerate(self.turn.get("tools", [])):
            content.append(NS(type="tool_use", id=f"tu_{i}", name=name, input=inp))
        stop = self.turn.get("stop") or ("tool_use" if self.turn.get("tools") else "end_turn")
        return NS(stop_reason=stop, content=content)


class FakeClient:
    """client.beta.messages.stream(...) — har chaqiruvda navbatdagi skript qadamini qaytaradi.

    Qadam: dict yoki callable(messages) -> dict. dict: text, tools=[(name, input)], stop, raise.
    """

    def __init__(self, script: list):
        self.script = list(script)
        self.calls: list[dict] = []
        self.beta = NS(messages=NS(stream=self._stream))

    def _stream(self, messages, **kw):
        self.calls.append({"messages": copy.deepcopy(_plain(messages)), "kw": kw})
        step = self.script[min(len(self.calls) - 1, len(self.script) - 1)]
        turn = step(messages) if callable(step) else step
        return FakeStream(turn)


def _plain(messages):
    """SimpleNamespace bloklarni deepcopy uchun oddiy dict'ga aylantiradi."""
    out = []
    for m in messages:
        c = m["content"]
        if isinstance(c, list):
            c = [vars(b).copy() if isinstance(b, NS) else b for b in c]
        out.append({"role": m["role"], "content": c})
    return out


def _tool_result_text(messages) -> str:
    for m in reversed(messages):
        if m["role"] == "user" and isinstance(m["content"], list):
            for b in m["content"]:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    return b["content"]
    return ""


@pytest.fixture(scope="module")
def offline(engine):
    return ChatAgent(engine, enabled=False)


def ask(agent, message, **kw):
    return run(collect(agent, ChatRequest(message=message, **kw)))


# ---------------------------------------------------------------- 1) shablon rejimi (kalit yo'q)
TEMPLATE_DIALOGS = [
    ("Assalomu aleykum", "greeting", ["Va alaykum assalom", "Novda AI"]),
    ("Xop men dorixona ochmoqchiman", "start", ["Ajoyib", "qaysi tuman"]),
    ("Samarqand shahrida zichlik qanday?", "location", ["Samarqand"]),
    ("Nurofen narxi?", "price", ["bazamizda yo'q"]),
    ("Kafe ochmoqchiman", "other_biz", ["Kechirasiz", "tez orada"]),
    ("Ertaga ob-havo qanday?", "other_biz", ["Kechirasiz", "dorixona"]),
]


@pytest.mark.parametrize("msg,intent,must", TEMPLATE_DIALOGS, ids=[d[0] for d in TEMPLATE_DIALOGS])
def test_template_dialogs(offline, msg, intent, must):
    r = ask(offline, msg)
    assert r["meta"]["mode"] == "template" and r["meta"]["intent"] == intent
    assert r["done"]["writer"] == "template" and r["done"]["mode"] == "template"
    # foydalanuvchiga ochiq aytiladi
    assert r["text"].startswith(NO_AI)
    assert any(c.get("type") == "notice" and c.get("kind") == "no_ai" for c in r["cards"])
    for m in must:
        assert m.lower() in r["text"].lower(), (msg, r["text"])


def test_template_greeting_is_not_other_business(offline):
    for msg in ("Assalomu alaykum", "assalomu aleykum!", "Salom", "Rahmat", "Здравствуйте"):
        r = ask(offline, msg)
        assert r["meta"]["intent"] in ("greeting", "thanks"), msg
        assert "faqat dorixona" not in r["text"] and "только по аптечному" not in r["text"], msg


def test_template_density_has_number_and_source(offline):
    r = ask(offline, "Samarqand shahrida zichlik qanday?")
    assert any(c["type"] == "location" for c in r["cards"])
    assert re.search(r"\d", r["text"].replace(NO_AI, ""))
    assert r["sources"]


def test_template_my_district_uses_profile(offline):
    # profilda faqat viloyat — qaysi tumanligini so'raydi ("bazada yo'q" emas)
    r = ask(offline, "Mening tumanimda dorixonalar zichligi qanday?", profile=Profile(region="Samarqand"))
    assert "Samarqand viloyati" in r["text"] and "bazamizda yo'q" not in r["text"]
    # profilda tuman bor — o'sha tuman bo'yicha javob
    r = ask(offline, "Mening tumanimda dorixonalar zichligi qanday?",
            profile=Profile(region="Samarqand", district_id=_district_id(offline, "Urgut")))
    assert any(c["type"] == "location" for c in r["cards"])
    assert "Urgut" in r["text"]


def _district_id(agent, name):
    df = agent.e.store.df("districts")
    return str(df[df["district"].str.contains(name)].iloc[0]["district_id"])


# ---------------------------------------------------------------- 2) AI rejimi (soxta Claude)
def test_ai_greeting_goes_through_claude(engine):
    fc = FakeClient([{"text": "Va alaykum assalom! Men Novda AI, dorixona ochishda yordam beraman. Qayerda ochmoqchisiz?"}])
    r = ask(ChatAgent(engine, client=fc), "Assalomu aleykum")
    assert len(fc.calls) == 1
    assert r["meta"]["mode"] == "ai" and r["done"]["writer"] == "claude"
    assert r["text"].startswith("Va alaykum assalom!")
    assert not any(c.get("kind") == "no_ai" for c in r["cards"])  # "shablon" belgisi yo'q


def test_ai_request_shape(engine):
    fc = FakeClient([{"text": "Ajoyib qaror! Qaysi tumanda ochmoqchisiz?"}])
    ask(ChatAgent(engine, client=fc), "Xop men dorixona ochmoqchiman",
        profile=Profile(region="Samarqand"), stage="idea")
    call = fc.calls[0]
    kw = call["kw"]
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    names = {t["name"] for t in kw["tools"]}
    assert {"search_drug_prices", "get_drug_analogs", "search_law", "get_district_stats", "find_nearby",
            "geocode_place", "cost_calculator", "save_to_passport"} <= names
    ctx = call["messages"][-1]["content"][0]["text"]
    assert "profile_region: Samarqand viloyati" in ctx and "business_stage: idea" in ctx
    assert call["messages"][-1]["content"][1]["text"] == "Xop men dorixona ochmoqchiman"


def test_history_is_sent(engine):
    hist = []
    for i in range(15):
        hist.append({"role": "user", "text": f"savol {i}"})
        hist.append({"role": "assistant", "text": f"javob {i}"})
    fc = FakeClient([{"text": "Yaxshi, davom etamiz."}])
    ask(ChatAgent(engine, client=fc), "Davom etamiz", history=hist)
    msgs = fc.calls[0]["messages"]
    assert len(msgs) == 21  # oxirgi 20 ta + yangi xabar
    assert msgs[0] == {"role": "user", "content": "savol 5"}
    assert msgs[-2] == {"role": "assistant", "content": "javob 14"}
    roles = [m["role"] for m in msgs]
    assert all(a != b for a, b in zip(roles, roles[1:]))


def test_clean_history_edges():
    h = clean_history([{"role": "assistant", "text": "salom"}, {"role": "user", "text": "a"},
                       {"role": "user", "text": "b"}, {"role": "system", "text": "x"}, {"role": "user", "text": " "}])
    assert h == [{"role": "user", "content": "a\n\nb"}, {"role": "assistant", "content": "…"}]


def test_tool_loop_density(engine):
    """Claude get_district_stats chaqiradi, keyin vosita natijasidagi raqam bilan javob yozadi."""

    def answer(messages):
        res = _tool_result_text(messages)
        num = re.search(r"dorixonalar (\d[\d ]*) ta", res).group(1)
        return {"text": f"Samarqand shahrida bazamiz bo'yicha **{num}** ta dorixona bor. Joyni aniqlashtiramizmi?"}

    fc = FakeClient([
        {"text": "Hozir tekshiraman.", "tools": [("get_district_stats", {"place": "Samarqand shahri", "district_id": None})]},
        answer,
    ])
    r = ask(ChatAgent(engine, client=fc), "Samarqand shahrida zichlik qanday?")
    assert len(fc.calls) == 2
    assert r["done"]["writer"] == "claude" and r["done"]["tools"] == ["get_district_stats"]
    assert any(s["stage"] == "place" for s in r["status"])
    assert any(c["type"] == "location" for c in r["cards"])
    assert r["sources"]
    loc = [p["location"] for p in r["patches"] if "location" in p]
    assert loc and "Samarqand" in loc[0]["district"]
    # ikkinchi chaqiruvda tool_result yuborilgan
    second = fc.calls[1]["messages"]
    assert second[-1]["role"] == "user" and second[-1]["content"][0]["type"] == "tool_result"
    assert "Hozir tekshiraman." in r["text"] and "\n\n" in r["text"]


def test_not_found_tool(engine):
    def answer(messages):
        assert "NOT_FOUND" in _tool_result_text(messages)
        return {"text": "Bu ma'lumot bazamizda yo'q. Narxni Sog'liqni saqlash vazirligining referent narxlar ro'yxatida tekshiring."}

    fc = FakeClient([{"tools": [("search_drug_prices", {"query": "Nurofen", "include_analogs": False})]}, answer])
    r = ask(ChatAgent(engine, client=fc), "Nurofen narxi?")
    assert "bazamizda yo'q" in r["text"] and r["done"]["writer"] == "claude"


def test_grounding_rewrite(engine):
    """Bazada yo'q raqam -> qayta yozish so'raladi (system xabar bilan), yangi javob qabul qilinadi."""
    fc = FakeClient([
        {"text": "Nurofen narxi 45 000 so'm atrofida."},
        {"text": "Bu ma'lumot bazamizda yo'q. Rasmiy referent narxlar ro'yxatini tekshiring."},
    ])
    r = ask(ChatAgent(engine, client=fc), "Nurofen narxi?")
    assert len(fc.calls) == 2
    sys_msgs = [m for m in fc.calls[1]["messages"] if m["role"] == "system"]
    assert sys_msgs and "fact checker" in sys_msgs[0]["content"]
    assert "45 000" not in r["text"] and "bazamizda yo'q" in r["text"]
    assert r["done"]["writer"] == "claude_rewrite" and r["done"]["problems"] >= 1


def test_grounding_filter_after_rewrite(engine):
    """Qayta yozishda ham xato bo'lsa — faqat tekshiruvdan o'tgan gaplar qoladi."""
    fc = FakeClient([
        {"text": "Ijara oyiga 7 500 000 so'm bo'ladi."},
        {"text": "Ijara oyiga 7 500 000 so'm bo'ladi. Ijara narxini o'zingiz aniqlab, menga yozing."},
    ])
    r = ask(ChatAgent(engine, client=fc), "Ijara qancha bo'ladi?")
    assert "7 500 000" not in r["text"]
    assert "Ijara narxini o'zingiz aniqlab" in r["text"]


def test_conversation_is_not_checked(engine):
    """Oddiy suhbat gaplari (raqamsiz) grounding'ga tushmaydi."""
    fc = FakeClient([{"text": "Ajoyib, bu juda yaxshi qaror! Qaysi shaharda ochmoqchisiz? Binongiz bormi yoki ijaraga olasizmi?"}])
    r = ask(ChatAgent(engine, client=fc), "Xop men dorixona ochmoqchiman")
    assert r["resets"] == 0 and r["done"]["writer"] == "claude" and len(fc.calls) == 1


def test_numbers_from_user_are_allowed(engine):
    fc = FakeClient([{"text": "Yaxshi, maydon 60 m² va ijara oyiga 5 000 000 so'm deb yozib qo'ydim."}])
    r = ask(ChatAgent(engine, client=fc), "Binoni ijaraga olaman, 60 kv metr, oyiga 5 000 000 so'm")
    assert "5 000 000" in r["text"] and r["done"]["writer"] == "claude"


def test_api_failure_falls_back_to_template(engine):
    err = __import__("anthropic").APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    fc = FakeClient([{"raise": err}])
    r = ask(ChatAgent(engine, client=fc), "Assalomu aleykum")
    assert r["meta"]["mode"] == "ai"  # avval AI urinib ko'rildi
    assert r["done"]["writer"] == "template" and r["done"]["reason"] == "api_error"
    assert r["text"].startswith(NO_AI) and "Va alaykum assalom" in r["text"]
    assert any(c.get("kind") == "no_ai" for c in r["cards"])


def test_api_status_error_mid_stream(engine):
    import anthropic
    resp = httpx.Response(529, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    err = anthropic.APIStatusError("overloaded", response=resp, body=None)
    fc = FakeClient([{"text": "Hozir tekshiraman.", "tools": [("search_law", {"query": "litsenziya", "detailed": False})]},
                     {"raise": err}])
    r = ask(ChatAgent(engine, client=fc), "Litsenziya uchun nima kerak?")
    assert r["done"]["writer"] == "template" and r["text"].startswith(NO_AI)


def test_no_personal_data_to_claude(engine):
    fc = FakeClient([{"text": "Va alaykum assalom!"}])
    req = ChatRequest(message="Salom", profile=Profile(region="Toshkent shahri"), passport={"notes": "x"})
    run(collect(ChatAgent(engine, client=fc), req))
    blob = str(fc.calls[0])
    assert "jshshir" not in blob.lower() and "pinfl" not in blob.lower()


# ---------------------------------------------------------------- 3) haqiqiy Claude API (ixtiyoriy)
LIVE = os.environ.get("NOVDA_LIVE_TESTS") == "1"
live = pytest.mark.skipif(not LIVE, reason="NOVDA_LIVE_TESTS=1 bo'lganda ishlaydi (haqiqiy API, pullik)")


@pytest.fixture(scope="module")
def ai(engine):
    a = ChatAgent(engine, enabled=True)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        from app.config import settings  # noqa: F401  (.env yuklanadi)
    return a


def _live(ai, msg, history=None, **kw):
    r = run(collect(ai, ChatRequest(message=msg, history=history or [], **kw)))
    print(f"\n>>> {msg}\n<<< [{r['done']['writer']}, {r['done']['ms']} ms, tools={r['done']['tools']}] {r['text'][:300]}")
    assert r["done"]["writer"] in ("claude", "claude_rewrite"), r["done"]
    return r


@live
def test_live_greeting(ai):
    r = _live(ai, "Assalomu aleykum")
    assert re.search(r"alaykum|alaikum|assalom", r["text"], re.I)
    assert "faqat dorixona" not in r["text"]


@live
def test_live_start_with_history(ai):
    hist = [{"role": "user", "text": "Assalomu aleykum"},
            {"role": "assistant", "text": "Va alaykum assalom! Men Novda AI. Qanday yordam bera olaman?"}]
    r = _live(ai, "Xop men dorixona ochmoqchiman", history=hist)
    assert "?" in r["text"]


@live
def test_live_density(ai):
    r = _live(ai, "Samarqand shahrida zichlik qanday?")
    assert "get_district_stats" in r["done"]["tools"]
    assert re.search(r"\d", r["text"]) and r["sources"]


@live
def test_live_not_found(ai):
    r = _live(ai, "Nurofen narxi?")
    assert "bazamizda yo'q" in r["text"].lower().replace("’", "'")


@live
def test_live_other_business(ai):
    r = _live(ai, "Kafe ochmoqchiman")
    assert re.search(r"kechir|uzr", r["text"], re.I) and "dorixona" in r["text"].lower()


@live
def test_live_off_topic(ai):
    r = _live(ai, "Ertaga ob-havo qanday?")
    assert "dorixona" in r["text"].lower() and not r["done"]["tools"]
