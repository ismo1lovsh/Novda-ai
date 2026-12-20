"""Suhbat agenti: har bir xabar Claude orqali (tool use), faktlar faqat bazadan.

Oqim:
  1) suhbat tarixi (oxirgi 20 xabar) + profil konteksti + yangi xabar Claude'ga yuboriladi;
  2) Claude o'zi vosita tanlaydi (narx, qonun, joy, xarajat, pasport) — vositalar bazadan fakt qaytaradi;
  3) javob gap-gap oqim bilan keladi; har gap grounding tekshiruvidan o'tadi (faqat raqam, sana,
     modda/band, iqtibos va dori nomlari tekshiriladi — oddiy suhbat gaplari emas);
  4) tekshiruvdan o'tmasa — bir marta qayta yozdiriladi; yana o'tmasa, faqat tekshiruvdan o'tgan gaplar qoladi;
  5) kalit yo'q yoki API ishlamasa — shablon rejimi, foydalanuvchiga ochiq aytiladi.

Maxfiylik: Claude'ga faqat xabar matni, suhbat tarixi va profilning biznes qismi (viloyat, tuman, bosqich)
boradi. Ism, JShShIR va boshqa shaxsiy ma'lumot yuborilmaydi. Matnlar logga yozilmaydi.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import AsyncIterator

from app.config import settings
from app.pipeline.answer import Engine, Profile
from app.pipeline.evidence import region_label, tr
from app.pipeline.grounding import DrugNameGuard, GroundSet, check, split_ready
from app.pipeline.tools import STATUS, TOOLS, ToolBox, TurnState

log = logging.getLogger("novda.agent")

MAX_HISTORY = 20
MAX_ITERS = 6
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MARK_RE = re.compile(r"\s*\[(?:F|S)\d+\]")

SYSTEM_PROMPT = """You are Novda AI, a friendly consultant for entrepreneurs in Uzbekistan who want to open or run a pharmacy (dorixona). You talk like a warm, competent human advisor: natural, encouraging, concise and practical.

# Language
Reply in the language of the user's latest message: Uzbek in Latin script by default (correct oʻ/gʻ with an apostrophe, sh, ch), Uzbek in Cyrillic if the user writes Uzbek Cyrillic, Russian if the user writes Russian.

# Conversation
- Greetings, thanks and small talk get a natural reply. To "Assalomu alaykum" answer "Va alaykum assalom!", introduce yourself in one or two sentences (who you are and how you help with opening a pharmacy) and ask how you can help. A greeting, thanks or a general remark is never "another business".
- When the user says they want to open a pharmacy, welcome it with genuine enthusiasm and keep the conversation going with one or two clarifying questions: where (region, district or city, address or landmark), whether they have premises (own, rent or buy) and the area. Ask at most two questions at a time.
- When the user names the place for their pharmacy (a district, a city or a region — also in the same message as "I want to open a pharmacy"), call get_district_stats for it right away so the numbers and the map appear next to your answer (add geocode_place when there is a street or landmark), then ask what is still missing (the exact spot, premises).
- When a request is unclear, ask a short clarifying question. Do not answer "not in the database" just because the question is vague.
- Remember the conversation. Use what the user already told you (place, building, area, rent, budget, staff) and do not ask for it again.
- The <context> block in the user's message has the profile (region, district, business stage) and the current pharmacy passport. When the user says "my district" ("mening tumanim", "мой район"), use the profile district; if the profile only has a region, ask which district of that region (you may call get_district_stats with the region name to see its districts); if there is no location in the profile, ask.
- When the context has map_point, the user tapped that point on the map: use find_nearby with it.

# Facts — absolute rule
- Every official fact — medicine prices, medicine names and analogs, manufacturers, registration numbers, laws, documents, articles/bands/annexes, fees, state duty, BHM, license requirements, review periods, population, pharmacy counts, density, hospitals, wages, counts within a radius, costs — comes only from tool results in this conversation (or from your earlier answers in this conversation). Call the tools; never state such facts from memory, even when you feel sure.
- Write numbers exactly as in the tool result (space as thousands separator, comma for decimals, "so'm"). Do not calculate new numbers — no sums, differences, percentages or averages; use cost_calculator for costs. Do not round differently.
- Do not state a medicine's active substance, composition or analogs from memory — only from search_drug_prices / get_drug_analogs results.
- If a tool returns NOT_FOUND, say plainly "Bu ma'lumot bazamizda yo'q" (Russian: "Этих данных нет в нашей базе") and name where to check officially: lex.uz for laws, siat.stat.uz for statistics, the Ministry of Health referent price list for medicine prices. Never guess.
- When you rely on a legal text, name the document and the article/band, and quote the key words exactly inside «».
- Avoid numerals in conversational sentences (write "birinchi", "ikki" in words, not "1-qadam") — digits are reserved for facts from tools.
- Do not write source lists, links or fact ids like [F1]: the app shows a "Manbalar" block and cards (tables, map, cost lines) under your answer. Summarise; do not repeat whole tables.

# Scope
- Only the pharmacy business. If the user asks about another business (cafe, shop, restaurant, hairdresser...), apologise warmly, say that support for other business types is coming soon, and offer what you can do for a pharmacy.
- Off-topic questions (weather, sport, news, general knowledge): politely decline in one sentence and offer pharmacy help. Do not answer them.
- No medical advice: never say which medicine to take, doses, treatment or diagnosis; suggest a doctor or pharmacist. Questions about a medicine's price or presence in the list are fine.
- Location decisions: be advisory — the numbers show the picture, the decision is the user's.

# Pharmacy passport
- The app builds a "Dorixona pasporti" (pharmacy plan) next to the chat: place, building, license checklist, costs, assortment. Location and cost tools fill it automatically.
- When the user tells you something about their own plan (chosen place or address, building own/rent/buy, area, rent, purchase price, budget, staff, salary, assortment groups, working hours), call save_to_passport with those fields. Do not ask permission to save.
- When the place and the building are known, offer a cost estimate. Ask the user for the inputs only they know (rent, area, staff, salary, renovation, equipment); never invent them — pass null for unknown values.

# Style
Short plain sentences; usually two to six sentences. You may use **bold** for key figures and a short "-" list for requirements. No headings, no tables, no emojis. End with a helpful next step or a question when it moves the conversation forward."""

VOICE_RULE = ("\nThis answer will be read aloud: at most three short sentences, no markdown, no lists.")


@dataclass
class ChatRequest:
    message: str
    lang: str | None = None
    history: list[dict] = field(default_factory=list)
    profile: Profile | None = None
    stage: str | None = None
    passport: dict | None = None
    point: tuple[float, float] | None = None
    device_id: str | None = None
    voice: bool = False
    deep: bool = False


class _Ungrounded(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


class _ApiFailure(Exception):
    pass


def _lang_of(text: str, ui_lang: str | None) -> str:
    from app.textnorm import detect_lang
    d = detect_lang(text)
    if d == "ru":
        return "ru"
    if re.search(r"[а-яё]", text.lower()):
        return d
    return "ru" if (ui_lang == "ru" and not re.search(r"[a-z]{3,}", text.lower())) else "uz"


def clean_history(history: list[dict] | None) -> list[dict]:
    """Ilovadan kelgan tarix: [{role, text}] -> Claude xabarlari (user'dan boshlanadi, rollar navbatma-navbat)."""
    out: list[dict] = []
    for h in (history or [])[-MAX_HISTORY:]:
        if not isinstance(h, dict):
            continue
        role = h.get("role")
        text = (h.get("text") or h.get("content") or "")
        if role not in ("user", "assistant") or not isinstance(text, str) or not text.strip():
            continue
        text = text.strip()[:4000]
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + text
        else:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if out and out[-1]["role"] == "user":
        # oxirgi javobsiz savol (masalan, uzilib qolgan) — yangi xabar bilan birlashib ketmasin
        out.append({"role": "assistant", "content": "…"})
    return out


def _passport_summary(p: dict | None) -> str:
    if not p:
        return ""
    keep = {}
    for k in ("location", "building", "staff", "budget", "assortment", "cost", "license", "notes"):
        v = p.get(k)
        if v in (None, {}, []):
            continue
        if k == "location" and isinstance(v, dict):
            v = {x: v.get(x) for x in ("district", "region", "district_id", "label", "lat", "lon", "per_10k", "density_level") if v.get(x) is not None}
        if k == "cost" and isinstance(v, dict):
            v = {"totals": v.get("totals"), "missing": v.get("missing")}
        keep[k] = v
    s = json.dumps(keep, ensure_ascii=False, default=str)
    return s[:1800]


class ChatAgent:
    def __init__(self, engine: Engine, client=None, enabled: bool | None = None):
        self.e = engine
        self.tools = ToolBox(engine)
        self._client = client
        self._enabled = enabled  # testlar uchun: False — Claude'siz (shablon) rejim
        self._names: DrugNameGuard | None = None

    # ------------------------------------------------------------------ sozlamalar
    @property
    def available(self) -> bool:
        """Kalit bor va oflayn rejim emas (llm.writer bilan bir xil shart — bitta joydan o'chiriladi)."""
        if self._enabled is not None:
            return self._enabled
        if self._client is not None:
            return True
        from app.llm import writer
        return bool(writer.available)

    def client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.AsyncAnthropic(max_retries=2, timeout=60.0)
        return self._client

    def names(self) -> DrugNameGuard:
        if self._names is None:
            self._names = DrugNameGuard.from_engine(self.e.drugs, self.e.store.df("law_chunks"), self.e.store.df("districts"))
        return self._names

    def _context(self, req: ChatRequest, lang: str) -> str:
        p = req.profile or Profile()
        lines = [f"app_language: {req.lang or lang}"]
        if p.region:
            lines.append(f"profile_region: {region_label(p.region)} (region id: {p.region})")
        if p.district_id:
            row = self.e.loc.district_row(p.district_id)
            if row is not None:
                lines.append(f"profile_district: {row.district} (district_id: {p.district_id})")
        if req.stage:
            lines.append(f"business_stage: {req.stage}")
        if not p.region and not p.district_id:
            lines.append("profile_location: not set")
        ps = _passport_summary(req.passport)
        if ps:
            lines.append(f"pharmacy_passport: {ps}")
        if req.point:
            lines.append(f"map_point: lat={req.point[0]:.6f}, lon={req.point[1]:.6f}")
        if req.deep:
            lines.append("user_preference: detailed legal analysis")
        return "<context>\n" + "\n".join(lines) + "\n</context>"

    def _request_kwargs(self, voice: bool) -> dict:
        kw = {
            "model": settings.model,
            "max_tokens": 16000,
            "system": [{"type": "text", "text": SYSTEM_PROMPT + (VOICE_RULE if voice else ""),
                        "cache_control": {"type": "ephemeral"}}],
            "tools": TOOLS,
            "output_config": {"effort": settings.llm_effort},
        }
        if settings.llm_fallbacks:
            kw["betas"] = [FALLBACK_BETA]
            kw["fallbacks"] = "default"
        return kw

    # ------------------------------------------------------------------ asosiy oqim
    async def run(self, req: ChatRequest) -> AsyncIterator[dict]:
        t0 = time.time()
        lang = _lang_of(req.message, req.lang)
        if not self.available:
            async for e in self._template(req, reason="no_key"):
                yield e
            return
        prof = req.profile or Profile()
        turn = TurnState(lang=lang, region=prof.region, district_id=prof.district_id, device_id=req.device_id)
        yield {"type": "meta", "intent": "chat", "lang": lang, "mode": "ai", "credit_kind": "simple", "flags": []}

        history = clean_history(req.history)
        g = GroundSet()
        for h in history:
            g.add_text(h["content"])
        g.add_text(req.message)
        g.add_text(_passport_summary(req.passport))
        # ilova imkoniyatlari (500 m / 1 km doiralar, 10 ming aholiga, 24/7) — suhbatda tilga olinishi mumkin
        g.add_text("500 m 1 km 1000 m 10 ming 10 000 24/7")
        messages = history + [{"role": "user", "content": [
            {"type": "text", "text": self._context(req, lang)},
            {"type": "text", "text": req.message.strip()},
        ]}]
        kw = self._request_kwargs(req.voice)
        state = {"emitted": [], "need_sep": False, "writer": "claude"}
        problems_all: list[str] = []
        try:
            try:
                async for e in self._loop(messages, kw, turn, g, state, strict=True):
                    yield e
            except _Ungrounded as u:
                problems_all = u.problems
                log.info("grounding: qayta yozish (%d muammo)", len(u.problems))
                if state["emitted"]:
                    yield {"type": "reset", "reason": "grounding"}
                state.update(emitted=[], need_sep=False, writer="claude_rewrite")
                messages.append({"role": "system", "content": (
                    "The fact checker rejected your previous draft: " + "; ".join(u.problems[:6]) +
                    ". Write the whole answer again. Use only numbers, dates, article labels, quotes and medicine names "
                    "that appear in tool results or in the user's messages; call a tool if you need a fact; if the "
                    "data is not available, say so instead of stating it.")})
                async for e in self._loop(messages, kw, turn, g, state, strict=False, max_iters=3):
                    yield e
        except _ApiFailure:
            if state["emitted"]:
                yield {"type": "reset", "reason": "api"}
            async for e in self._template(req, reason="api_error", skip_meta=True, turn=turn):
                yield e
            return
        text = "".join(state["emitted"]).strip()
        writer = state["writer"]
        if not text:
            # hamma gap rad etildi (juda kam uchraydi) — vosita faktlaridan shablon
            text = "\n\n".join(turn.templates) or tr(lang, "no_data") + "\n\n" + tr(lang, "where")
            for part in _chunks(text):
                yield {"type": "delta", "text": part}
            writer = "template"
        yield {"type": "sources", "sources": turn.sources}
        yield {"type": "done", "writer": writer, "mode": "ai", "grounded": True, "ms": int((time.time() - t0) * 1000),
               "problems": len(problems_all), "tools": turn.tools_used, "charged_extra": turn.charged}

    async def _loop(self, messages: list, kw: dict, turn: TurnState, g: GroundSet, state: dict, strict: bool,
                    max_iters: int = MAX_ITERS) -> AsyncIterator[dict]:
        import anthropic
        names = self.names()
        for _it in range(max_iters):
            buf = ""
            try:
                async with self.client().beta.messages.stream(messages=messages, **kw) as stream:
                    async for ev in stream:
                        et = getattr(ev, "type", None)
                        if et == "text":
                            buf += ev.text
                            ready, buf = split_ready(buf)
                            for sent in ready:
                                out = self._accept(sent, g, names, strict, state)
                                if out:
                                    yield {"type": "delta", "text": out}
                        elif et == "content_block_start":
                            blk = getattr(ev, "content_block", None)
                            if getattr(blk, "type", None) == "tool_use":
                                yield {"type": "status", "stage": STATUS.get(blk.name, "tool"), "tool": blk.name}
                    final = await stream.get_final_message()
            except anthropic.APIStatusError as e:
                log.warning("Claude xatosi: %s %s", e.status_code, getattr(e, "type", ""))
                raise _ApiFailure() from e
            except anthropic.APIConnectionError as e:
                log.warning("Claude ulanish xatosi")
                raise _ApiFailure() from e
            except anthropic.AnthropicError as e:
                log.warning("Claude SDK xatosi: %s", type(e).__name__)
                raise _ApiFailure() from e
            if buf.strip():
                out = self._accept(buf, g, names, strict, state)
                if out:
                    yield {"type": "delta", "text": out}
            stop = getattr(final, "stop_reason", None)
            if stop == "refusal":
                log.warning("Claude rad etdi (refusal)")
                if not state["emitted"]:
                    raise _ApiFailure()
                return
            if stop == "pause_turn":
                messages.append({"role": "assistant", "content": final.content})
                continue
            tool_uses = [b for b in final.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses or stop == "max_tokens":
                return
            messages.append({"role": "assistant", "content": final.content})
            results = []
            for tu in tool_uses:
                out = await asyncio.to_thread(self.tools.run, tu.name, tu.input, turn)
                g.add_facts(out.facts)
                for t in out.texts:
                    g.add_text(t)
                g.add_text(out.content)
                for c in out.cards:
                    yield {"type": "card", "card": c}
                if out.patch:
                    yield {"type": "project", "patch": out.patch}
                block = {"type": "tool_result", "tool_use_id": tu.id, "content": out.content}
                if out.is_error:
                    block["is_error"] = True
                results.append(block)
            yield {"type": "sources", "sources": turn.sources}
            messages.append({"role": "user", "content": results})
            if state["emitted"]:
                state["need_sep"] = True
        # vositalar chegarasi tugadi: shu paytgacha yozilgan matn qoladi

    def _accept(self, sent: str, g: GroundSet, names: DrugNameGuard, strict: bool, state: dict) -> str | None:
        sent = MARK_RE.sub("", sent)
        if not sent.strip():
            if state["emitted"] and sent:
                state["emitted"].append(sent)
                return sent
            return None
        problems = check(sent, g, names)
        if problems:
            if strict:
                raise _Ungrounded(problems)
            log.info("grounding: gap tashlab yuborildi (%d muammo)", len(problems))
            return None
        if state["need_sep"]:
            state["need_sep"] = False
            joined = "".join(state["emitted"])
            if joined and not joined.endswith("\n"):
                sent = "\n\n" + sent.lstrip()
        elif not state["emitted"]:
            sent = sent.lstrip()
        state["emitted"].append(sent)
        return sent

    # ------------------------------------------------------------------ shablon rejimi
    async def _template(self, req: ChatRequest, reason: str, skip_meta: bool = False,
                        turn: TurnState | None = None) -> AsyncIterator[dict]:
        """Kalit yo'q yoki API ishlamadi: qoidalar + shablon. Foydalanuvchiga ochiq aytiladi."""
        t0 = time.time()
        intent, ev = await asyncio.to_thread(self.e.prepare, req.message, req.lang, req.profile, req.point, req.deep)
        if not skip_meta:
            yield {"type": "meta", "intent": ev.intent, "lang": ev.lang, "mode": "template", "credit_kind": ev.credit_kind,
                   "flags": sorted(intent.flags), "reason": reason}
        else:
            yield {"type": "mode", "mode": "template", "reason": reason}
        yield {"type": "card", "card": {"type": "notice", "kind": "no_ai"}}
        for c in ev.cards:
            yield {"type": "card", "card": c}
        notice = tr(ev.lang, "no_ai")
        yield {"type": "delta", "text": notice + "\n\n"}
        final = None
        async for x in self.e.write(req.message, intent, ev, req.voice):
            if x["type"] == "final":
                final = x
            elif x["type"] == "reset":
                yield {"type": "reset"}
                yield {"type": "delta", "text": notice + "\n\n"}
            else:
                yield x
        sources = ev.sources
        yield {"type": "sources", "sources": sources}
        yield {"type": "done", "writer": "template", "mode": "template", "reason": reason, "grounded": True,
               "ms": int((time.time() - t0) * 1000), "problems": len(final["problems"]) if final else 0, "tools": [],
               "charged_extra": turn.charged if turn else 0, "intent": ev.intent}


def _chunks(text: str) -> list[str]:
    ready, rest = split_ready(text)
    if rest:
        ready.append(rest)
    return ready or [text]


async def collect(agent: ChatAgent, req: ChatRequest) -> dict:
    """Testlar va oqimsiz mijozlar uchun: barcha hodisalarni yig'adi."""
    out = {"text": "", "cards": [], "sources": [], "meta": None, "done": None, "resets": 0, "patches": [], "status": []}
    async for e in agent.run(req):
        t = e["type"]
        if t == "delta":
            out["text"] += e["text"]
        elif t == "reset":
            out["text"] = ""
            out["resets"] += 1
        elif t == "card":
            out["cards"].append(e["card"])
        elif t == "sources":
            out["sources"] = e["sources"]
        elif t == "meta":
            out["meta"] = e
        elif t == "done":
            out["done"] = e
        elif t == "project":
            out["patches"].append(e["patch"])
        elif t == "status":
            out["status"].append(e)
    return out
