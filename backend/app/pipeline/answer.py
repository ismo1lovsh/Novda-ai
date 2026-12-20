"""Javob oqimi (engine).

  1) classify   — savol turi va tili
  2) search     — dori narxlari / qonun moddalari / tuman ko'rsatkichlari
  3) evidence   — faktlar + manbalar + kartochkalar + shablon javob
  4) write      — Claude faqat faktlardan yozadi (gap-gap oqim), har gap grounding tekshiruvidan o'tadi
  5) fallback   — xato bo'lsa: bir marta qayta yozish, yana xato bo'lsa — shablon (jadval) javob
"""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from typing import AsyncIterator

from app.llm import Writer, WriterError, writer as default_writer
from app.pipeline.classify import Intent, classify
from app.pipeline.evidence import (
    Evidence, build_cost_intro, build_law, build_location, build_price, build_static, region_label, tr,
)
from app.pipeline.grounding import GroundSet, check, split_ready
from app.search.drugs import DrugIndex
from app.search.laws import LawIndex
from app.services import cost as cost_mod
from app.services.location import LocationService
from app.store import Store

MARK_RE = re.compile(r"\s*\[F\d+\]")


@dataclass
class Profile:
    region: str | None = None
    district_id: str | None = None


class Engine:
    def __init__(self, store: Store, writer: Writer | None = None):
        self.store = store
        self.writer = writer or default_writer
        self.drugs = DrugIndex(store.df("prices"))
        self.laws = LawIndex(store.df("law_chunks"), store.df("law_docs"))
        self.loc = LocationService(
            store.df("districts"), store.df("district_neighbors"), store.df("pharmacies"),
            store.df("osm_pharmacies"), store.df("osm_health"), store.frames.get("regions_geo"),
            store.frames.get("osm_places"),
        )
        self._official = None

    # ------------------------------------------------------------------ rasmiy qiymatlar (kesh)
    def official(self) -> dict:
        if self._official is None:
            ov = cost_mod.official_values(self.store.df("law_chunks"))
            o = {"bhm": ov.bhm, "app_mult": ov.app_fee_mult, "duty_mult": ov.duty_mult,
                 "min_area": ov.min_area, "min_area_branch": ov.min_area_branch,
                 "fee_src": ov.app_fee_source, "bhm_src": ov.bhm_source}
            if ov.bhm and ov.app_fee_mult:
                o["fee_app"] = ov.bhm * ov.app_fee_mult
            if ov.bhm and ov.duty_mult:
                o["fee_duty"] = ov.bhm * ov.duty_mult
            self._official = o
        return self._official

    def refresh_points(self) -> int:
        n = self.store.refresh_geocode()
        if n:
            self.loc.refresh_points(self.store.df("pharmacies"))
        return n

    # ------------------------------------------------------------------ 1-3: tayyorlash
    def location_evidence(self, ev: Evidence, district_id: str, point: tuple[float, float] | None = None,
                          ambiguous: bool = False) -> None:
        st = self.loc.district_stats(district_id)
        if st is None:
            build_static(ev, "missing")
            return
        nbs = []
        for nid in self.loc.neighbor_ids(district_id):
            s = self.loc.district_stats(nid)
            if s:
                nbs.append({k: s.get(k) for k in ("district_id", "district", "region", "pharmacies_count",
                                                   "population", "pharmacies_per_10k")})
        nearby = self.loc.nearby(point[0], point[1]) if point else None
        mp = self.loc.map_payload(district_id, point)
        build_location(ev, st, nbs, nearby, mp, self.loc.assess(st, ev.lang), ambiguous, self.updated())

    def cost_result(self, inp: dict, lang: str = "uz") -> dict:
        """Xarajat hisobi (kalkulyator sahifasi, chatdagi cost_calculator vositasi va PDF uchun bitta joy)."""
        did = inp.get("district_id")
        if did and self.loc.district_row(did) is None:
            did = None
        lat, lon = inp.get("lat"), inp.get("lon")
        point = (float(lat), float(lon)) if lat is not None and lon is not None else None
        if did is None and point:
            did = self.loc.district_of_point(*point)
        location = None
        if did:
            st = self.loc.district_stats(did)
            if st:
                location = {"stats": st, "nearby": self.loc.nearby(*point) if point else None,
                            "assess": self.loc.assess(st, lang),
                            "neighbors": [{k: s.get(k) for k in ("district", "pharmacies_per_10k")}
                                          for s in (self.loc.district_stats(n) for n in self.loc.neighbor_ids(did)) if s],
                            "map": self.loc.map_payload(did, point)}
        inp = {**inp, "district_id": did}
        return cost_mod.calculate(inp, self.store.df("law_chunks"), self.drugs.df, lang, location)

    def updated(self) -> dict:
        """Jadval -> fetched_at (manbalar panelida «yangilangan» sanasi uchun)."""
        if getattr(self, "_updated", None) is None:
            m = self.store.frames.get("meta_tables")
            self._updated = ({r["table_name"]: r.get("fetched_at") for r in m.to_dict("records")}
                             if m is not None else {})
        return self._updated

    def prepare(self, question: str, lang: str | None = None, profile: Profile | None = None,
                point: tuple[float, float] | None = None, deep: bool = False) -> tuple[Intent, Evidence]:
        profile = profile or Profile()
        drugs = self.drugs.find(question)
        strong_drugs = [d for d in drugs if d.score >= 90]
        districts = self.loc.find_districts(question, region_hint=profile.region)
        intent = classify(question, drug_found=bool(strong_drugs), district_found=bool(districts) or point is not None)
        if lang in ("uz", "ru"):
            intent.lang = lang if not re.search(r"[а-яё]", question.lower()) else intent.lang
        ev = Evidence(intent=intent.kind, lang=intent.lang)
        deep = deep or "deep" in intent.flags

        if intent.kind == "price":
            if "manufacturer" in intent.flags and not strong_drugs:
                strong_drugs = self.drugs.find_manufacturer(question)
            terms = self.drugs.candidate_terms(question)
            asked = min(terms, key=len) if terms and not strong_drugs else None
            build_price(ev, strong_drugs, self.drugs, intent.flags, asked=asked)
        elif intent.kind == "law":
            hits = self.laws.search(question, lang=intent.lang, k=5 if deep else 3)
            hits = [h for h in hits if h.score >= 8.0]
            build_law(ev, hits, self.store.frames.get("law_docs"), deep)
        elif intent.kind == "location":
            did = None
            amb = False
            if point is not None:
                did = self.loc.district_of_point(*point)
            if did is None and districts:
                did, amb = districts[0].district_id, districts[0].ambiguous
            if did is None and profile.district_id and self.loc.district_row(profile.district_id) is not None:
                did = profile.district_id
            if did is None:
                # "bazada yo'q" deb qochmaymiz — qaysi tuman ekanini so'raymiz
                ask = (tr(ev.lang, "ask_district_region").format(region=region_label(profile.region, ev.lang)) if profile.region
                       else tr(ev.lang, "ask_district"))
                build_static(ev, "ask", ask)
            else:
                self.location_evidence(ev, did, point, amb)
        elif intent.kind == "cost":
            build_cost_intro(ev, self.official())
            did = districts[0].district_id if districts else profile.district_id
            if did:
                ev.cards[-1]["district_id"] = did
        elif intent.kind == "other_biz":
            build_static(ev, "off_topic" if "off_topic" in intent.flags else "other_biz")
        elif intent.kind in ("medical", "greeting", "start", "thanks"):
            build_static(ev, intent.kind)
        else:
            # aniqlanmagan, lekin dorixonaga oid — qonunlardan qidirib ko'ramiz
            hits = (self.laws.search(question, lang=intent.lang, k=3)
                    if "pharma" in intent.flags and self.laws.topics_for(question) else [])
            hits = [h for h in hits if h.score >= 12.0]
            if hits:
                ev.intent = "law"
                build_law(ev, hits, self.store.frames.get("law_docs"), False)
            else:
                build_static(ev, "missing")
        return intent, ev

    # ------------------------------------------------------------------ 4-5: yozish
    async def write(self, question: str, intent: Intent, ev: Evidence, voice: bool = False) -> AsyncIterator[dict]:
        """Hodisalar: delta (matn bo'lagi), reset (avvalgi matnni o'chirish), final (yakuniy holat)."""
        if not ev.use_llm or not self.writer.available or not ev.facts:
            text = ev.template
            for part in _chunks(text):
                yield {"type": "delta", "text": part}
            yield {"type": "final", "writer": "template", "grounded": True, "text": text, "problems": []}
            return
        g = GroundSet.from_facts(ev.facts)
        lang = "uz-cyrl" if intent.lang == "uz" and re.search(r"[ўқғҳ]", question.lower()) else intent.lang
        system, user = Writer.build_prompt(question, ev.intent, lang, ev.facts, ev.writer_hint, voice,
                                           tr(intent.lang, "no_data"))
        emitted: list[str] = []
        buf = ""
        problems: list[str] = []
        try:
            async for delta in self.writer.stream(system, user):
                buf += delta
                ready, buf = split_ready(buf)
                for sent in ready:
                    sent = MARK_RE.sub("", sent)
                    p = check(sent, g)
                    if p:
                        problems = p
                        raise _Ungrounded()
                    emitted.append(sent)
                    yield {"type": "delta", "text": sent}
            if buf.strip():
                sent = MARK_RE.sub("", buf)
                p = check(sent, g)
                if p:
                    problems = p
                    raise _Ungrounded()
                emitted.append(sent)
                yield {"type": "delta", "text": sent}
            yield {"type": "final", "writer": "claude", "grounded": True, "text": "".join(emitted), "problems": []}
            return
        except _Ungrounded:
            pass
        except WriterError as e:
            if emitted:
                yield {"type": "reset"}
            for part in _chunks(ev.template):
                yield {"type": "delta", "text": part}
            yield {"type": "final", "writer": "template", "grounded": True, "text": ev.template,
                   "problems": [], "llm_error": str(e)}
            return
        # bir marta qayta yozish (xatolar ko'rsatilgan holda)
        if emitted:
            yield {"type": "reset"}
        fix = user + "\n\nYOUR PREVIOUS DRAFT BROKE RULE 1: " + "; ".join(problems[:6]) + \
            ". Rewrite using only numbers, names and article labels that appear in FACTS."
        try:
            text = MARK_RE.sub("", await self.writer.complete(system, fix))
            p2 = check(text, g)
        except WriterError:
            text, p2 = "", ["llm_error"]
        if text.strip() and not p2:
            for part in _chunks(text):
                yield {"type": "delta", "text": part}
            yield {"type": "final", "writer": "claude_rewrite", "grounded": True, "text": text, "problems": problems}
            return
        for part in _chunks(ev.template):
            yield {"type": "delta", "text": part}
        yield {"type": "final", "writer": "template", "grounded": True, "text": ev.template,
               "problems": problems + p2}

    async def answer(self, question: str, lang: str | None = None, profile: Profile | None = None,
                     point: tuple[float, float] | None = None, deep: bool = False, voice: bool = False) -> AsyncIterator[dict]:
        t0 = time.time()
        intent, ev = await asyncio.to_thread(self.prepare, question, lang, profile, point, deep)
        yield {"type": "meta", "intent": ev.intent, "lang": ev.lang, "credit_kind": ev.credit_kind,
               "flags": sorted(intent.flags)}
        for c in ev.cards:
            yield {"type": "card", "card": c}
        final = None
        async for e in self.write(question, intent, ev, voice):
            if e["type"] == "final":
                final = e
            else:
                yield e
        yield {"type": "sources", "sources": ev.sources}
        yield {"type": "done", "writer": final["writer"] if final else "template",
               "grounded": final["grounded"] if final else True, "ms": int((time.time() - t0) * 1000),
               "problems": len(final["problems"]) if final else 0}

    async def answer_full(self, question: str, **kw) -> dict:
        """Testlar va oqimsiz mijozlar uchun: barcha hodisalarni yig'ib qaytaradi."""
        out = {"text": "", "cards": [], "sources": [], "meta": None, "done": None, "resets": 0}
        async for e in self.answer(question, **kw):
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
        return out


class _Ungrounded(Exception):
    pass


def _chunks(text: str) -> list[str]:
    """Shablon matnni gaplarga bo'lib yuboramiz (ilovada oqim ko'rinishi uchun)."""
    ready, rest = split_ready(text)
    if rest:
        ready.append(rest)
    return ready or [text]
