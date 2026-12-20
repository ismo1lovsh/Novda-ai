"""Dalillar (faktlar) va shablon javoblar.

Har bir fakt — bazadan olingan bitta aniq ma'lumot va uning manbasi. Claude faqat shu faktlardan yozadi;
shablon javob ham faqat shulardan quriladi (Claude ishlamasa yoki grounding o'tmasa).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from app.search.drugs import DrugIndex, DrugMatch
from app.search.laws import LawHit

# ------------------------------------------------------------------ formatlash


def fmt_num(v, decimals: int | None = None) -> str:
    """14560 -> '14 560';  20092.8 -> '20 092,80';  1.81 -> '1,81'."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    v = float(v)
    if decimals is None:
        decimals = 0 if abs(v - round(v)) < 1e-9 else 2
    s = f"{v:,.{decimals}f}"
    return s.replace(",", " ").replace(".", ",")


def fmt_money(v, lang="uz") -> str:
    return fmt_num(v) + (" so'm" if lang != "ru" else " сум")


@dataclass
class Fact:
    id: str
    text: str
    source_id: str
    numbers: list[float] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)


@dataclass
class Evidence:
    intent: str
    lang: str
    facts: list[Fact] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    cards: list[dict] = field(default_factory=list)
    template: str = ""
    writer_hint: str = ""
    credit_kind: str = "simple"
    use_llm: bool = True

    def add_source(self, src: dict) -> str:
        for s in self.sources:
            if s.get("key") == src.get("key"):
                return s["id"]
        sid = f"S{len(self.sources) + 1}"
        self.sources.append({**src, "id": sid})
        return sid

    def add_fact(self, text: str, source_id: str, numbers=None, labels=None, names=None) -> Fact:
        f = Fact(f"F{len(self.facts) + 1}", text, source_id, list(numbers or []), list(labels or []), list(names or []))
        self.facts.append(f)
        return f


T = {
    "uz": {
        "no_data": "Bu ma'lumot bazamizda yo'q.",
        "where": "Rasmiy manbalar: lex.uz (qonun hujjatlari), siat.stat.uz (statistika), data.gov.uz (ochiq ma'lumotlar).",
        "medical": "Bu savol bo'yicha shifokor yoki farmatsevtga murojaat qiling.",
        "medical_more": "Men dori narxi, dorixona ochish qonunchiligi, joy tanlash va xarajatlar bo'yicha yordam bera olaman.",
        "other_biz": ("Kechirasiz, hozircha Novda AI faqat dorixona biznesi bo'yicha maslahat beradi. Boshqa biznes turlari "
                      "(kafe, do'kon va boshqalar) tez orada qo'shiladi. Dorixona bo'yicha esa bajonidil yordam beraman: "
                      "joy tanlash, litsenziya talablari, dori narxlari va ochilish xarajatlari."),
        "off_topic": ("Kechirasiz, bu savolga javob bera olmayman — men faqat dorixona biznesi bo'yicha yordam beraman. "
                      "Dorixona ochish, dori narxlari yoki litsenziya haqida so'rasangiz, xursand bo'laman."),
        "greeting": ("Va alaykum assalom! Men Novda AI — dorixona ochmoqchi bo'lgan tadbirkorlar uchun yordamchiman. "
                     "Joy tanlash, litsenziya va qonunlar, dori narxlari hamda ochilish xarajatlarini hisoblashda yordam beraman. "
                     "Nimadan boshlaymiz?"),
        "thanks": "Arzimaydi! Yana savollaringiz bo'lsa, bemalol yozing.",
        "start": ("Ajoyib qaror! Dorixona ochishda bosqichma-bosqich yordam beraman: joy tanlash, litsenziya talablari, "
                  "xarajatlar va assortiment. Boshlash uchun ayting: qaysi tuman yoki shaharda ochmoqchisiz? "
                  "Binongiz bormi — o'zingiznikimi, ijaraga olasizmi yoki sotib olasizmi?"),
        "ask_district": "Qaysi tuman yoki shaharni nazarda tutyapsiz? Nomini yozing (masalan: «Urgut tumani»).",
        "ask_district_region": "Profilingizda {region} ko'rsatilgan. Uning qaysi tumani yoki shahrini nazarda tutyapsiz?",
        "no_ai": "Hozir AI bilan aloqa yo'q, oddiy rejimda javob beryapman.",
        "decision": "Raqamlar shuni ko'rsatadi, qaror sizniki.",
    },
    "ru": {
        "no_data": "Этих данных нет в нашей базе.",
        "where": "Официальные источники: lex.uz (законодательство), siat.stat.uz (статистика), data.gov.uz (открытые данные).",
        "medical": "По этому вопросу обратитесь к врачу или фармацевту.",
        "medical_more": "Я помогаю с ценами на лекарства, законодательством для аптек, выбором места и расчётом затрат.",
        "other_biz": ("Извините, пока Novda AI консультирует только по аптечному бизнесу. Другие виды бизнеса (кафе, магазин "
                      "и другие) скоро добавятся. А по аптеке с радостью помогу: выбор места, лицензионные требования, "
                      "цены на лекарства и затраты на открытие."),
        "off_topic": ("Извините, на этот вопрос я не отвечу — я консультирую только по аптечному бизнесу. "
                      "Спросите про открытие аптеки, цены на лекарства или лицензию — с радостью помогу."),
        "greeting": ("Здравствуйте! Я Novda AI — помощник для предпринимателей, которые хотят открыть аптеку. "
                     "Помогаю с выбором места, лицензией и законами, ценами на лекарства и расчётом затрат на открытие. "
                     "С чего начнём?"),
        "thanks": "Пожалуйста! Если появятся вопросы — пишите.",
        "start": ("Отличное решение! Помогу по шагам: выбор места, лицензионные требования, затраты и ассортимент. "
                  "Для начала скажите: в каком районе или городе хотите открыть аптеку? Есть ли помещение — своё, "
                  "в аренду или планируете покупку?"),
        "ask_district": "Какой район или город вы имеете в виду? Напишите название (например: «Ургутский район»).",
        "ask_district_region": "В вашем профиле указан регион {region}. Какой район или город этого региона вы имеете в виду?",
        "no_ai": "Сейчас нет связи с ИИ, отвечаю в простом режиме.",
        "decision": "Цифры показывают картину, решение за вами.",
    },
}


def tr(lang: str, key: str) -> str:
    return T["ru" if lang == "ru" else "uz"][key]


def region_label(region: str | None, lang: str = "uz") -> str:
    """"Samarqand" -> "Samarqand viloyati"; "Toshkent shahri" va Qoraqalpog'iston o'zgarmaydi."""
    if not region:
        return ""
    if lang == "ru":
        return region
    low = region.lower()
    if "shahri" in low or "respublika" in low or "qoraqalpog" in low or "viloyat" in low:
        return region
    return f"{region} viloyati"


# ------------------------------------------------------------------ narxlar

PRICE_SOURCE_KEY = "excel:prices"


def build_price(ev: Evidence, matches: list[DrugMatch], idx: DrugIndex, flags: set[str], limit: int = 8,
                asked: str | None = None) -> None:
    lang = ev.lang
    ru = lang == "ru"
    if not matches:
        what = f"«{asked}» " if asked else ""
        ev.template = (
            tr(lang, "no_data") + " "
            + (f"Препарат {what}не найден в справочнике референтных цен. " if ru else
               f"{what}referent narxlar ro'yxatida topilmadi. ")
            + ("Проверьте название (торговое или МНН) — например, «парацетамол» или «метформин»." if ru else
               "Nomini (savdo nomi yoki xalqaro nomi — MNN) tekshirib ko'ring, masalan: «paratsetamol», «metformin».")
            + "\n\n" + tr(lang, "where"))
        ev.use_llm = False
        ev.cards.append({"type": "notice", "kind": "missing", "what": asked})
        return
    m = matches[0]
    rows = m.rows.copy()
    rows = rows.sort_values("retail_uzs")
    upd = rows.iloc[0]["fetched_at"]
    sid = ev.add_source({"key": PRICE_SOURCE_KEY, "type": "excel", "title": "referent-prices.xlsx",
                         "detail": ("Справочник референтных цен" if ru else "Referent narxlar ro'yxati"),
                         "updated": upd, "rows": []})
    src = next(s for s in ev.sources if s["id"] == sid)
    shown = rows.head(limit)
    src["rows"] = sorted(set(src["rows"]) | set(int(x) for x in shown.source_row))
    kind = {"trade": "savdo nomi" if not ru else "торговое название", "mnn": "MNN (xalqaro nom)" if not ru else "МНН",
            "reg": "ro'yxat raqami" if not ru else "рег. номер"}.get(m.match_type, m.match_type)
    n = len(rows)
    rmin, rmax = rows.retail_uzs.min(), rows.retail_uzs.max()
    shown_name = m.name
    if m.match_type in ("mnn", "trade") and m.query and m.query.lower() != m.name.lower():
        shown_name = f"{m.query[:1].upper() + m.query[1:]} ({m.name})"
    if ru:
        head = f"По запросу «{shown_name}» ({kind}) в справочнике найдено позиций: {n}. Розничная цена: от {fmt_money(rmin, lang)} до {fmt_money(rmax, lang)}."
    else:
        head = f"«{shown_name}» ({kind}) bo'yicha ro'yxatda {n} ta qadoq topildi. Chakana narx: {fmt_money(rmin)} dan {fmt_money(rmax)} gacha."
    ev.add_fact(head, sid, [n, rmin, rmax], names=[m.name, m.query, shown_name])
    lines = []
    for r in shown.to_dict("records"):
        cur = r["currency"]
        ceil = f"{fmt_num(r['ceiling_price'])} {cur}" if cur != "UZS" else fmt_money(r["ceiling_price"], lang)
        if ru:
            t = (f"{r['trade_name']} — {r['package']}; производитель: {r['manufacturer']}; рег. № {r['reg_number']}; "
                 f"предельная цена: {ceil}; оптовая: {fmt_money(r['wholesale_uzs'], lang)}; розничная: {fmt_money(r['retail_uzs'], lang)} "
                 f"(строка {int(r['source_row'])})")
        else:
            t = (f"{r['trade_name']} — {r['package']}; ishlab chiqaruvchi: {r['manufacturer']}; ro'yxat raqami {r['reg_number']}; "
                 f"chegaraviy narx: {ceil}; ulgurji: {fmt_money(r['wholesale_uzs'])}; chakana: {fmt_money(r['retail_uzs'])} "
                 f"({int(r['source_row'])}-qator)")
        ev.add_fact(t, sid, [r["ceiling_price"], r["wholesale_uzs"], r["retail_uzs"], r["source_row"]],
                    names=[r["trade_name"], r["manufacturer"], r["mnn"] or ""])
        lines.append(r)
    usd = rows[rows.currency != "UZS"]
    if len(usd):
        note = ("Предельная цена импортных препаратов указана в валюте (USD/EUR/RUB); оптовая и розничная — в сумах."
                if ru else "Import dorilarning chegaraviy narxi valyutada (USD/EUR/RUB) berilgan; ulgurji va chakana narx — so'mda.")
        ev.add_fact(note, sid)
    analog_rows = []
    if "analogs" in flags or m.match_type in ("trade", "reg"):
        a = idx.analogs(rows)
        for r in a.head(6).to_dict("records"):
            t = (f"Аналог (тот же МНН «{r['mnn']}»): {r['trade_name']} — {r['package']}, розничная {fmt_money(r['retail_uzs'], lang)} (строка {int(r['source_row'])})"
                 if ru else f"Analog (MNN «{r['mnn']}»): {r['trade_name']} — {r['package']}, chakana {fmt_money(r['retail_uzs'])} ({int(r['source_row'])}-qator)")
            ev.add_fact(t, sid, [r["retail_uzs"], r["source_row"]], names=[r["trade_name"], r["mnn"] or ""])
            analog_rows.append(r)
            src["rows"] = sorted(set(src["rows"]) | {int(r["source_row"])})
    ev.cards.append({
        "type": "price", "query": m.query, "match": {"name": m.name, "type": m.match_type, "score": m.score},
        "total": n, "rows": [DrugIndex.row_public(r) for r in lines],
        "analogs": [DrugIndex.row_public(r) for r in analog_rows],
        "other_matches": [{"name": x.name, "type": x.match_type} for x in matches[1:5]],
        "source_id": sid, "updated": upd,
    })
    # shablon
    parts = [head]
    best = lines[0]
    if ru:
        parts.append(f"Самая низкая розничная цена: {best['trade_name']} ({best['package']}) — {fmt_money(best['retail_uzs'], lang)}, "
                     f"оптовая {fmt_money(best['wholesale_uzs'], lang)}.")
        if analog_rows:
            parts.append("Аналоги с тем же МНН: " + "; ".join(f"{r['trade_name']} — {fmt_money(r['retail_uzs'], lang)}" for r in analog_rows[:4]) + ".")
        parts.append("Полная таблица — в карточке ниже.")
    else:
        parts.append(f"Eng arzon chakana narx: {best['trade_name']} ({best['package']}) — {fmt_money(best['retail_uzs'])}, "
                     f"ulgurji {fmt_money(best['wholesale_uzs'])}.")
        if analog_rows:
            parts.append("Bir xil MNN'li analoglar: " + "; ".join(f"{r['trade_name']} — {fmt_money(r['retail_uzs'])}" for r in analog_rows[:4]) + ".")
        parts.append("To'liq jadval — quyidagi kartochkada.")
    ev.template = " ".join(parts)
    ev.writer_hint = ("Narx savoli. 2-4 qisqa gap: nechta qadoq topildi, eng arzon va eng qimmat chakana narx, "
                      "kerak bo'lsa analoglar. Jadvalni takrorlama — u kartochkada.")


# ------------------------------------------------------------------ qonunlar

def law_source(ev: Evidence, c: dict) -> str:
    return ev.add_source({
        "key": f"lex:{c['doc_key']}:{c['lang']}:{c['article']}", "type": "lex", "title": c["doc_title"],
        "number": c.get("doc_number"), "date": c.get("doc_date"), "detail": c["article"], "url": c["url"],
        "updated": c.get("fetched_at"), "doc_key": c["doc_key"], "lang": c["lang"],
    })


def _quote(text: str, n: int = 700) -> str:
    text = text.strip()
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " …"


def build_law(ev: Evidence, hits: list[LawHit], docs: pd.DataFrame | None, deep: bool) -> None:
    lang = ev.lang
    ru = lang == "ru"
    if not hits:
        ev.template = tr(lang, "no_data") + "\n\n" + tr(lang, "where")
        ev.use_llm = False
        ev.cards.append({"type": "notice", "kind": "missing"})
        return
    items = []
    lines = []
    for i, h in enumerate(hits, 1):
        c = h.chunk
        sid = law_source(ev, c)
        title = c["doc_title"]
        num = c.get("doc_number")
        date = c.get("doc_date")
        meta = ", ".join(x for x in [f"№ {num}" if num else None, date] if x)
        q = _quote(c["text"], 900 if deep else 600)
        if ru:
            ft = f"Документ: «{title}» ({meta}). {c['article']}. Текст: «{q}» Ссылка: {c['url']}"
        else:
            ft = f"Hujjat: «{title}» ({meta}). {c['article']}. Matn: «{q}» Havola: {c['url']}"
        ev.add_fact(ft, sid, labels=[c["article"]], names=[title])
        lang_note = None
        if ru and c["lang"] != "ru":
            lang_note = "Официальный русский текст этого приложения на lex.uz не опубликован — приведён текст на узбекском."
        items.append({"doc_key": c["doc_key"], "doc_title": title, "doc_number": num, "doc_date": date,
                      "article": c["article"], "article_title": c.get("article_title"), "chapter": c.get("chapter"),
                      "text": q, "full": len(c["text"]) > len(q), "url": c["url"], "lang": c["lang"],
                      "lang_note": lang_note, "source_id": sid, "updated": c.get("fetched_at")})
        lines.append(f"{i}. **{title}** ({meta}), {c['article']}:\n«{q}»")
    ev.cards.append({"type": "law", "items": items})
    intro = "Согласно документам из нашей базы:" if ru else "Bazamizdagi hujjatlarga ko'ra:"
    ev.template = intro + "\n\n" + "\n\n".join(lines)
    ev.writer_hint = ("Qonunchilik savoli. Faqat faktlardagi modda/band matnlariga tayangan holda qisqa xulosa yoz (3-6 gap), "
                      "har bir da'vodan keyin hujjat nomi va modda/bandni ko'rsat. Muhim joyni «» ichida aynan iqtibos qil. "
                      "Faktlarda yo'q talab yoki raqamni qo'shma.")
    ev.credit_kind = "law_deep" if deep else "law_short"


# ------------------------------------------------------------------ joylashuv

def build_location(ev: Evidence, stats: dict, neighbors: list[dict], nearby: dict | None, map_payload: dict,
                   assess: dict, ambiguous: bool = False, updated: dict | None = None) -> None:
    updated = updated or {}
    lang = ev.lang
    ru = lang == "ru"
    st = stats
    sid_ph = ev.add_source({"key": "excel:pharmacies", "type": "excel", "title": "Ozbekiston_dorixonalari.xlsx",
                            "detail": f"{st['region']}, {st['district']}", "updated": updated.get("pharmacies")})
    sid_siat = ev.add_source({"key": "siat:246", "type": "siat", "title": "siat.stat.uz",
                              "detail": ("население #246, больницы #1418, поликлиники #1362, зарплата #500" if ru else
                                         "aholi #246, shifoxonalar #1418, poliklinikalar #1362, ish haqi #500"),
                              "url": "https://siat.stat.uz", "updated": updated.get("siat_indicators")})
    name = st["district"]
    reg = st["region"]
    pop = st.get("population")
    per = st.get("pharmacies_per_10k")
    rper = st.get("region_per_10k")
    if ru:
        f1 = (f"{name} ({reg}): население {fmt_num(pop)} человек ({st.get('population_year')} г.), аптек {st['pharmacies_count']}, "
              f"на 10 тысяч жителей — {fmt_num(per)}; в среднем по региону — {fmt_num(rper)}.")
    else:
        f1 = (f"{name} ({reg}): aholi {fmt_num(pop)} kishi ({st.get('population_year')}-yil), dorixonalar {st['pharmacies_count']} ta, "
              f"10 ming aholiga {fmt_num(per)} ta; viloyat o'rtachasi — {fmt_num(rper)}.")
    ev.add_fact(f1, sid_ph, [pop, st["pharmacies_count"], per, rper, st.get("population_year") or 0, 10000], names=[name, reg])
    if st.get("ratio_to_region") is not None:
        r = st["ratio_to_region"]
        lvl = assess.get("density_level")
        if ru:
            word = {"low": "ниже среднего по региону", "high": "выше среднего по региону", "avg": "на уровне среднего по региону"}[lvl]
            ev.add_fact(f"Плотность аптек {word}: {fmt_num(r)} от регионального показателя.", sid_ph, [r])
        else:
            word = {"low": "viloyat o'rtachasidan past", "high": "viloyat o'rtachasidan yuqori", "avg": "viloyat o'rtachasi darajasida"}[lvl]
            ev.add_fact(f"Dorixonalar zichligi {word}: viloyat ko'rsatkichining {fmt_num(r)} qismi.", sid_ph, [r])
    if st.get("people_per_pharmacy"):
        ev.add_fact((f"На одну аптеку приходится около {fmt_num(st['people_per_pharmacy'])} жителей." if ru else
                     f"Bitta dorixonaga taxminan {fmt_num(st['people_per_pharmacy'])} aholi to'g'ri keladi."), sid_ph,
                    [st["people_per_pharmacy"]])
    hp = []
    if st.get("hospitals") is not None:
        hp.append((f"больниц: {fmt_num(st['hospitals'])}" if ru else f"shifoxonalar: {fmt_num(st['hospitals'])}"))
    if st.get("polyclinics") is not None:
        hp.append((f"поликлиник: {fmt_num(st['polyclinics'])}" if ru else f"poliklinikalar: {fmt_num(st['polyclinics'])}"))
    if st.get("doctors") is not None:
        hp.append((f"врачей: {fmt_num(st['doctors'])}" if ru else f"shifokorlar: {fmt_num(st['doctors'])}"))
    if hp:
        yr = st.get("hospitals_year") or st.get("polyclinics_year")
        yr = int(float(yr)) if yr else None
        ev.add_fact(((f"Здравоохранение в районе ({yr} г.): " if ru else f"Tumanda sog'liqni saqlash ({yr}-yil): ") + ", ".join(hp) + "."),
                    sid_siat, [st.get("hospitals") or 0, st.get("polyclinics") or 0, st.get("doctors") or 0, yr or 0])
    if st.get("avg_wage"):
        yr = int(float(st["avg_wage_year"])) if st.get("avg_wage_year") else None
        ev.add_fact((f"Средняя номинальная зарплата в районе ({yr} г.): {fmt_money(st['avg_wage'], lang)}." if ru else
                     f"Tumandagi o'rtacha nominal ish haqi ({yr}-yil): {fmt_money(st['avg_wage'])}."), sid_siat,
                    [st["avg_wage"], yr or 0])
    nb_txt = []
    for nb in neighbors:
        nb_txt.append(f"{nb['district']} — {fmt_num(nb.get('pharmacies_per_10k'))}")
    if nb_txt:
        ev.add_fact(("Соседние районы (аптек на 10 тысяч жителей): " if ru else "Qo'shni tumanlar (10 ming aholiga dorixonalar): ")
                    + "; ".join(nb_txt) + ".", sid_ph, [nb.get("pharmacies_per_10k") or 0 for nb in neighbors] + [10000],
                    names=[nb["district"] for nb in neighbors])
    gp = st.get("geo_precision") or {}
    precise = gp.get("uy", 0) + gp.get("ko'cha", 0)
    if ru:
        ev.add_fact(f"Из {st['pharmacies_count']} аптек района точный адрес на карте (дом/улица) известен для {precise}; "
                    f"остальные показаны на уровне махалли или района.", sid_ph, [st["pharmacies_count"], precise])
    else:
        ev.add_fact(f"Tumandagi {st['pharmacies_count']} ta dorixonadan {precise} tasining xaritadagi aniq joyi (uy/ko'cha) ma'lum; "
                    f"qolganlari MFY yoki tuman darajasida ko'rsatilgan.", sid_ph, [st["pharmacies_count"], precise])
    if nearby:
        sid_osm = ev.add_source({"key": "osm", "type": "osm", "title": "OpenStreetMap",
                                 "detail": "© OpenStreetMap contributors (ODbL)", "url": "https://www.openstreetmap.org/copyright",
                                 "updated": updated.get("osm_health")})
        p = nearby["pharmacies"]
        h = nearby["health"]
        if ru:
            ev.add_fact(f"В радиусе 500 м: аптек с точным адресом — {p['500']}, больниц — {h['500']['hospital']}, поликлиник/клиник — {h['500']['clinic']}. "
                        f"В радиусе 1 км: аптек — {p['1000']}, больниц — {h['1000']['hospital']}, поликлиник/клиник — {h['1000']['clinic']}.",
                        sid_osm, [500, 1, p["500"], p["1000"], h["500"]["hospital"], h["500"]["clinic"], h["1000"]["hospital"], h["1000"]["clinic"]])
        else:
            ev.add_fact(f"500 m radiusda: aniq manzilli dorixonalar — {p['500']} ta, shifoxonalar — {h['500']['hospital']} ta, poliklinika/klinikalar — {h['500']['clinic']} ta. "
                        f"1 km radiusda: dorixonalar — {p['1000']} ta, shifoxonalar — {h['1000']['hospital']} ta, poliklinika/klinikalar — {h['1000']['clinic']} ta.",
                        sid_osm, [500, 1, p["500"], p["1000"], h["500"]["hospital"], h["500"]["clinic"], h["1000"]["hospital"], h["1000"]["clinic"]])
    ev.add_fact(tr(lang, "decision"), sid_ph)
    ev.cards.append({"type": "location", "stats": st, "neighbors": neighbors, "nearby": nearby, "assess": assess,
                     "ambiguous": ambiguous, "map": map_payload, "source_ids": [sid_ph, sid_siat]})
    # shablon
    parts = [f1]
    for f in ev.facts[1:]:
        if f.text != f1:
            parts.append(f.text)
    ev.template = " ".join(parts)
    ev.writer_hint = ("Joy tanlash savoli. 3-6 gap: aholi, dorixonalar soni va 10 ming aholiga zichlik, viloyat o'rtachasi bilan solishtirish, "
                      "shifoxona/poliklinikalar, qo'shni tumanlar. Maslahat ohangida, oxirida faktdagi 'qaror sizniki' jumlasi. "
                      "Qishloq/shahar farqini faqat raqamlar bilan izohla.")


# ------------------------------------------------------------------ xarajat (chatdan)

def build_cost_intro(ev: Evidence, official: dict) -> None:
    """Chatda "xarajatni hisobla" — rasmiy to'lovlar + kalkulyatorni boshlash tugmasi."""
    lang = ev.lang
    ru = lang == "ru"
    o = official
    if o.get("bhm") and o.get("fee_app") and o.get("fee_duty"):
        sid1 = ev.add_source({"key": "lex:licensing_unified:fees", "type": "lex", "title": o["fee_src"]["title"],
                              "number": o["fee_src"].get("number"), "date": o["fee_src"].get("date"),
                              "detail": "29-ilova, 6-7-band" if not ru else "приложение 29, пункты 6-7", "url": o["fee_src"]["url"],
                              "updated": o["fee_src"].get("updated")})
        sid2 = ev.add_source({"key": "lex:bhm", "type": "lex", "title": o["bhm_src"]["title"], "number": o["bhm_src"].get("number"),
                              "date": o["bhm_src"].get("date"), "detail": o["bhm_src"]["article"], "url": o["bhm_src"]["url"],
                              "updated": o["bhm_src"].get("updated")})
        if ru:
            ev.add_fact(f"Базовая расчётная величина (БРВ): {fmt_money(o['bhm'], lang)} (с 1 сентября 2026 г.).", sid2, [o["bhm"], 1, 2026])
            ev.add_fact(f"Сбор за рассмотрение заявления на лицензию аптеки: {fmt_num(o['app_mult'])} БРВ = {fmt_money(o['fee_app'], lang)}; "
                        f"государственная пошлина за выдачу лицензии: {fmt_num(o['duty_mult'])} БРВ = {fmt_money(o['fee_duty'], lang)} "
                        f"(приложение 29, пункты 6 и 7).", sid1, [o["app_mult"], o["fee_app"], o["duty_mult"], o["fee_duty"], 29, 6, 7],
                        labels=["приложение 29", "пункт 6", "пункт 7"])
        else:
            ev.add_fact(f"Bazaviy hisoblash miqdori (BHM): {fmt_money(o['bhm'])} (2026-yil 1-sentabrdan).", sid2, [o["bhm"], 1, 2026])
            ev.add_fact(f"Dorixona litsenziyasi arizasini ko'rib chiqish yig'imi: {fmt_num(o['app_mult'])} BHM = {fmt_money(o['fee_app'])}; "
                        f"litsenziya berilganligi uchun davlat boji: {fmt_num(o['duty_mult'])} BHM = {fmt_money(o['fee_duty'])} "
                        f"(29-ilova, 6- va 7-band).", sid1, [o["app_mult"], o["fee_app"], o["duty_mult"], o["fee_duty"], 29, 6, 7],
                        labels=["29-ilova", "6-band", "7-band"])
    if o.get("min_area"):
        ev.add_fact((f"Минимальная общая площадь помещений аптеки по лицензионным требованиям: {fmt_num(o['min_area'])} м² "
                     f"({fmt_num(o['min_area_branch'])} м² — для аптек с филиалами)." if ru else
                     f"Litsenziya talabiga ko'ra dorixona xonalarining jami maydoni: {fmt_num(o['min_area'])} m² "
                     f"(filiali bor dorixonalar uchun {fmt_num(o['min_area_branch'])} m²)."),
                    ev.sources[0]["id"] if ev.sources else "S1", [o["min_area"], o["min_area_branch"], 2])
    ev.cards.append({"type": "cost_start", "official": {k: o.get(k) for k in ("bhm", "fee_app", "fee_duty", "min_area")}})
    tail = ("Остальные статьи (аренда, ремонт, зарплата, товарный запас) зависят от ваших данных — нажмите «Рассчитать затраты» "
            "и ответьте на несколько вопросов." if ru else
            "Qolgan xarajatlar (ijara, ta'mir, ish haqi, dori zaxirasi) sizning ma'lumotlaringizga bog'liq — «Xarajatni hisoblash» "
            "tugmasini bosib, bir nechta savolga javob bering.")
    ev.template = " ".join(f.text for f in ev.facts) + " " + tail
    ev.add_fact(tail, ev.sources[0]["id"] if ev.sources else "S1")
    ev.use_llm = False
    ev.credit_kind = "simple"


def build_static(ev: Evidence, key: str, extra: str = "") -> None:
    lang = ev.lang
    if key == "medical":
        ev.template = tr(lang, "medical") + " " + tr(lang, "medical_more")
        ev.cards.append({"type": "notice", "kind": "medical"})
    elif key in ("other_biz", "off_topic"):
        ev.template = tr(lang, key)
        ev.cards.append({"type": "notice", "kind": "other_biz"})
    elif key == "greeting":
        ev.template = tr(lang, "greeting")
        ev.cards.append({"type": "quick_actions"})
    elif key in ("start", "thanks"):
        ev.template = tr(lang, key)
        if key == "start":
            ev.cards.append({"type": "ask_location"})
    elif key == "ask":
        ev.template = extra or tr(lang, "ask_district")
        ev.cards.append({"type": "ask_location"})
    else:
        ev.template = tr(lang, "no_data") + (" " + extra if extra else "") + "\n\n" + tr(lang, "where")
        ev.cards.append({"type": "notice", "kind": "missing"})
    ev.use_llm = False
