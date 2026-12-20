"""Xarajat va joy hisobi hamda "Dorixona pasporti" (biznes reja) — PDF (fpdf2).

Uslub ilovaning o'zidek: fil suyagi fon, oq kartochkalar, lojuvard sarlavhalar, feruza bezak, kam va nozik milliy naqsh
(faqat hoshiya, burchak va bo'lim ajratgichlarida — matn ustida emas). Shrift — Noto Sans (o'zbek lotin: oʻ, gʻ, sh, ch;
kirill), PDF ichiga joylanadi (boshqa kompyuterda ham harflar buzilmaydi). Bezaklar — app/services/pdf_art.py,
mini xarita — app/services/pdf_map.py.

Mazmun (bo'limlar, raqamlar, manbalar) — avvalgidek: cost.calculate natijasi + pasport (plan). Faqat ko'rinish yangi.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from fpdf import FPDF

from app.pipeline.evidence import fmt_num
from app.services import pdf_art as art
from app.services import pdf_map

logging.getLogger("fontTools").setLevel(logging.WARNING)  # shrift qismlash loglari shovqin qiladi

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
L, R, W = 18.0, 192.0, 174.0  # chap/o'ng chegara va matn kengligi (A4, mm)

TXT = {
    "uz": {"title": "Dorixona ochish: xarajat va joy hisobi", "made": "Tayyorlangan sana", "place": "Joy",
           "initial": "Bir martalik xarajatlar", "monthly": "Oylik xarajatlar", "item": "Modda", "amount": "Summa, so'm",
           "src": "Manba", "total": "Jami", "refs": "Ma'lumot uchun (jamiga qo'shilmagan)", "missing": "Kiritilmagan qatorlar",
           "warn": "Eslatmalar", "loc": "Joy ko'rsatkichlari", "sources": "Manbalar",
           "disclaimer": ("Hisob faqat rasmiy manbalar va siz kiritgan raqamlar asosida tuzilgan. Manbasi yo'q qatorlar "
                          "to'ldirilmagan. Raqamlar shuni ko'rsatadi, qaror sizniki."),
           "pop": "Aholi", "ph": "Dorixonalar", "per": "10 ming aholiga dorixona", "rper": "Viloyat o'rtachasi",
           "hosp": "Shifoxonalar / poliklinikalar", "near": "Radiusda (500 m / 1 km): dorixonalar", "nearh": "Radiusda (500 m / 1 km): shifoxona+klinika",
           "stock": "Dori zaxirasi tafsiloti",
           "plan_title": "Dorixona pasporti — biznes reja", "s_place": "Joy", "s_building": "Bino",
           "s_license": "Litsenziya talablari", "s_cost": "Xarajatlar", "s_assort": "Assortiment",
           "b_type": "Bino", "b_own": "o'zimniki", "b_rent": "ijara", "b_buy": "sotib olinadi", "b_area": "Maydon",
           "b_rent_m": "Oylik ijara", "b_buy_p": "Sotib olish narxi", "staff": "Xodimlar soni", "budget": "Byudjet",
           "lic_done": "bajarilgan", "lic_crit": "qo'pol buzilish hisoblanadigan talab", "empty": "To'ldirilmagan",
           "label": "Mo'ljal / manzil", "groups": "Tanlangan guruhlar", "notes": "Izohlar",
           # yangi ko'rinish matnlari
           "cover_title": "Dorixona pasporti", "cover_sub": "BIZNES REJA", "owner": "Tadbirkor", "doc": "Hujjat",
           "run_plan": "DORIXONA PASPORTI", "run_cost": "XARAJAT VA JOY HISOBI",
           "toc": "Mundarija", "kicker": "{n}-BO'LIM", "st_on": "to'ldirilgan", "st_off": "to'ldirilmagan",
           "ready": "Rejangiz 5 bo'limdan {n} tasi tayyor", "legend_on": "to'ldirilgan bo'lim",
           "legend_off": "hali to'ldirilmagan", "toc_end": "Manbalar va Novda AI muhri",
           "d_place": "Tuman ko'rsatkichlari, xarita, 500 m va 1 km atrofi", "d_building": "Bino turi, maydon, ijara yoki narx, xodimlar",
           "d_license": "Chop etib belgilash uchun talablar ro'yxati", "d_cost": "Bir martalik va oylik xarajatlar, tarkib grafigi",
           "d_assort": "Dori guruhlari va boshlang'ich zaxira",
           "src_siat": "Statistika agentligi · siat.stat.uz", "src_ph": "Dorixonalar ro'yxati (Ozbekiston_dorixonalari.xlsx)",
           "src_calc": "hisob: dorixonalar ÷ aholi × 10 000", "src_osm": "OpenStreetMap", "src_user": "siz kiritdingiz",
           "src_geo": "ro'yxat, geokodlangan manzillar", "year": "{y}-yil",
           "map_point": "Tanlangan nuqta", "map_ph": "Dorixona (ro'yxat, geokodlangan manzil)",
           "map_h": "Shifoxona / klinika (OpenStreetMap)", "r500": "500 m radiusda", "r1000": "1 km radiusda",
           "n_ph": "{n} ta dorixona", "n_h": "{n} ta shifoxona/klinika",
           "map_no_tiles": "Fon xaritasi yuklanmadi (internet yo'q) — sxema", "map_district_note": "Tuman chegarasi · nuqta tanlanmagan",
           "chart": "Xarajat tarkibi", "g_fees": "Litsenziya yig'imlari", "g_premises": "Bino (xarid, ta'mir)",
           "g_equip": "Jihozlar va dori zaxirasi", "g_rent": "Ijara", "g_salary": "Ish haqi", "g_other": "Kommunal va boshqa",
           "sum": "so'm", "lic_progress": "{n} talabdan {d} tasi ilovada belgilangan",
           "lic_hint": "Chop eting va bajarilgan talablarni katakchada belgilab boring.",
           "sign": "Tadbirkor imzosi", "date_l": "Sana", "ring": "NOVDA AI • DORIXONA PASPORTI",
           "seal_note": "Novda AI tomonidan ochiq rasmiy ma'lumotlar asosida tayyorlandi. Rasmiy hujjat emas.",
           "qr_cap": "Skanerlang — pasport ilovada ochiladi"},
    "ru": {"title": "Открытие аптеки: расчёт затрат и места", "made": "Дата", "place": "Место",
           "initial": "Единовременные затраты", "monthly": "Ежемесячные затраты", "item": "Статья", "amount": "Сумма, сум",
           "src": "Источник", "total": "Итого", "refs": "Для справки (не входит в итог)", "missing": "Не указано",
           "warn": "Замечания", "loc": "Показатели места", "sources": "Источники",
           "disclaimer": ("Расчёт составлен только по официальным источникам и вашим данным. Строки без источника не заполнялись. "
                          "Цифры показывают картину, решение за вами."),
           "pop": "Население", "ph": "Аптек", "per": "Аптек на 10 тыс. жителей", "rper": "В среднем по региону",
           "hosp": "Больницы / поликлиники", "near": "В радиусе (500 м / 1 км): аптек", "nearh": "В радиусе (500 м / 1 км): больниц+клиник",
           "stock": "Состав товарного запаса",
           "plan_title": "Паспорт аптеки — бизнес-план", "s_place": "Место", "s_building": "Помещение",
           "s_license": "Лицензионные требования", "s_cost": "Затраты", "s_assort": "Ассортимент",
           "b_type": "Помещение", "b_own": "своё", "b_rent": "аренда", "b_buy": "покупка", "b_area": "Площадь",
           "b_rent_m": "Аренда в месяц", "b_buy_p": "Цена покупки", "staff": "Сотрудников", "budget": "Бюджет",
           "lic_done": "выполнено", "lic_crit": "грубое нарушение", "empty": "Не заполнено",
           "label": "Ориентир / адрес", "groups": "Выбранные группы", "notes": "Заметки",
           "cover_title": "Паспорт аптеки", "cover_sub": "БИЗНЕС-ПЛАН", "owner": "Предприниматель", "doc": "Документ",
           "run_plan": "ПАСПОРТ АПТЕКИ", "run_cost": "РАСЧЁТ ЗАТРАТ И МЕСТА",
           "toc": "Содержание", "kicker": "РАЗДЕЛ {n}", "st_on": "заполнен", "st_off": "не заполнен",
           "ready": "Готово разделов: {n} из 5", "legend_on": "раздел заполнен",
           "legend_off": "ещё не заполнен", "toc_end": "Источники и печать Novda AI",
           "d_place": "Показатели района, карта, радиус 500 м и 1 км", "d_building": "Тип помещения, площадь, аренда или цена, сотрудники",
           "d_license": "Список требований — распечатайте и отмечайте", "d_cost": "Единовременные и ежемесячные затраты, структура",
           "d_assort": "Группы лекарств и стартовый запас",
           "src_siat": "Агентство статистики · siat.stat.uz", "src_ph": "Список аптек (Ozbekiston_dorixonalari.xlsx)",
           "src_calc": "расчёт: аптеки ÷ население × 10 000", "src_osm": "OpenStreetMap", "src_user": "введено вами",
           "src_geo": "список, геокодированные адреса", "year": "{y} г.",
           "map_point": "Выбранная точка", "map_ph": "Аптека (список, геокодированный адрес)",
           "map_h": "Больница / клиника (OpenStreetMap)", "r500": "В радиусе 500 м", "r1000": "В радиусе 1 км",
           "n_ph": "аптек: {n}", "n_h": "больниц/клиник: {n}",
           "map_no_tiles": "Фоновая карта не загрузилась (нет интернета) — схема", "map_district_note": "Граница района · точка не выбрана",
           "chart": "Структура затрат", "g_fees": "Лицензионные сборы", "g_premises": "Помещение (покупка, ремонт)",
           "g_equip": "Оборудование и запас", "g_rent": "Аренда", "g_salary": "Зарплата", "g_other": "Коммунальные и прочее",
           "sum": "сум", "lic_progress": "Отмечено в приложении: {d} из {n}",
           "lic_hint": "Распечатайте и отмечайте выполненные требования в клетках.",
           "sign": "Подпись предпринимателя", "date_l": "Дата", "ring": "NOVDA AI • ПАСПОРТ АПТЕКИ",
           "seal_note": "Подготовлено Novda AI на основе открытых официальных данных. Не является официальным документом.",
           "qr_cap": "Отсканируйте — паспорт откроется в приложении"},
}

SECTION_IDS = ("place", "building", "license", "cost", "assort")
CLOSING_H = 104.0  # oxirgi sahifa pastidagi blok: nihol, imzo, muhr, QR, izoh
TAG_COLORS = {"official": art.LAPIS, "user": art.PRIMARY, "mixed": art.WARN}


class _Doc(FPDF):
    def __init__(self, t: dict, mode: str, meta: dict):
        super().__init__(format="A4")
        self.t, self.mode, self.meta = t, mode, meta
        self.add_font("Noto", "", str(FONT_DIR / "NotoSans-Regular.ttf"))
        self.add_font("Noto", "B", str(FONT_DIR / "NotoSans-Bold.ttf"))
        self.add_font("NotoSB", "", str(FONT_DIR / "NotoSans-SemiBold.ttf"))
        self.fnt = {"r": ("Noto", ""), "sb": ("NotoSB", ""), "b": ("Noto", "B")}
        self.set_margins(L, 24, 18)
        self.set_auto_page_break(True, 24)
        self.set_page_background(art.IVORY)
        self.total_pages = None  # ikkinchi o'tishda aniq bo'ladi ("3 / 8")
        self.set_title(t["plan_title"] if mode == "plan" else t["title"])
        self.set_author("Novda AI")
        self.set_creator("Novda AI")
        self.sec_pages: dict[str, int] = {}

    # ---------------------------------------------------------------- yordamchilar
    def font(self, size, weight="r", color=art.TEXT):
        self.set_font(*self.fnt[weight], size)
        self.set_text_color(*color)

    def wrap(self, text, w, size, weight="r") -> list[str]:
        self.set_font(*self.fnt[weight], size)
        if not text:
            return []
        return [str(x) for x in self.multi_cell(w, 4, str(text), dry_run=True, output="LINES", align="L")]

    def lines(self, x, y, lines, size, lh, weight="r", color=art.TEXT, align="L", w=0.0):
        self.font(size, weight, color)
        for i, ln in enumerate(lines):
            tx = x
            if align == "C":
                tx = x + (w - self.get_string_width(ln)) / 2
            elif align == "R":
                tx = x + w - self.get_string_width(ln)
            self.text(tx, y + i * lh, ln)
        return y + len(lines) * lh

    def para(self, text, size=8.5, lh=4.3, weight="r", color=art.TEXT, x=L, w=W):
        ls = self.wrap(text, w, size, weight)
        self.need(len(ls) * lh + 1)
        y = self.get_y() + size * 0.3528 * 0.8
        self.lines(x, y, ls, size, lh, weight, color)
        self.set_y(self.get_y() + len(ls) * lh + 0.6)

    def need(self, h):
        if self.get_y() + h > self.page_break_trigger:
            self.add_page()

    def card(self, x, y, w, h, fill=art.WHITE, stroke=art.BORDER, r=2.0, dash=False):
        self.set_fill_color(*fill)
        self.set_draw_color(*stroke)
        self.set_line_width(0.25)
        if dash:
            self.set_dash_pattern(1.0, 0.8)
        self.rect(x, y, w, h, style="DF", round_corners=True, corner_radius=r)
        if dash:
            self.set_dash_pattern()

    def pill(self, x, y, text, color):
        self.font(6.2, "sb", color)
        w = self.get_string_width(text) + 3.2
        self.set_fill_color(*art.tint(color, 0.12))
        self.rect(x, y, w, 3.9, style="F", round_corners=True, corner_radius=1.6)
        self.text(x + 1.6, y + 2.8, text)
        return w

    # ---------------------------------------------------------------- sahifa tepasi va pasti
    def header(self):
        if self.page_no() == 1:
            return
        self.font(6.6, "sb", art.MUTED)
        self.set_char_spacing(0.9)
        self.text(L, 12.5, self.t["run_plan"] if self.mode == "plan" else self.t["run_cost"])
        self.set_char_spacing(0)
        right = " · ".join(x for x in (self.meta.get("doc_no"), self.meta.get("date")) if x)
        self.font(6.6, "r", art.MUTED)
        self.text(R - self.get_string_width(right), 12.5, right)
        self.set_draw_color(*art.BORDER)
        self.set_line_width(0.2)
        self.line(L, 14.6, R, 14.6)
        self.set_y(24)

    def footer(self):
        """Har sahifa pastida: ingichka atlas chizig'i, "Novda AI" va "3 / 8" ({nb} — jami sahifa, oxirida qo'yiladi)."""
        art.ikat_band(self, L, 281.2, W, 1.2, colors=(art.TURQ, art.LAPIS), notch=art.IVORY)
        self.font(7.6, "sb", art.LAPIS)
        self.text(L, 287.6, "Novda AI")
        wv = self.get_string_width("Novda AI ")
        self.font(7.2, "r", art.MUTED)
        self.text(L + wv, 287.6, "· " + (self.t["cover_title"] if self.mode == "plan" else self.t["title"]))
        num = f"{self.page_no()} / {self.total_pages or self.page_no()}"
        self.font(7.6, "sb", art.TEXT)
        self.text(R - self.get_string_width(num), 287.6, num)

    def resync(self):
        """fpdf2 rang/shrift holatini qayta yozdiradi (mundarija hujjat oxirida chiziladi — holat boshqa bo'lishi mumkin)."""
        self.set_fill_color(1, 2, 3)
        self.set_draw_color(1, 2, 3)
        self.set_text_color(1, 2, 3)
        self.set_font("Noto", "", 1.234)

    # ---------------------------------------------------------------- bo'lim sarlavhasi
    def section(self, sid: str, num: int, on: bool, title: str, force_new=False, min_space=78.0):
        # ajratgich (11 mm) + sarlavha + birinchi mazmun bir sahifada qolsin — sarlavha yolg'iz qolmasin
        if force_new or self.get_y() + 11 + min_space > self.page_break_trigger:
            self.add_page()
        elif self.get_y() > 30:
            self.set_y(self.get_y() + 4)
            art.divider(self, 105, self.get_y(), 60)
            self.set_y(self.get_y() + 7)
        self.start_section(f"{num}. {title}")
        self.sec_pages[sid] = self.page_no()
        y = self.get_y()
        self.font(7, "sb", art.PRIMARY)
        self.set_char_spacing(1.2)
        self.text(L, y + 3, self.t["kicker"].format(n=num))
        self.set_char_spacing(0)
        self.font(20, "b", art.LAPIS)
        self.text(L, y + 12.2, title)
        st = self.t["st_on"] if on else self.t["st_off"]
        self.font(7.4, "sb", art.LEAF_ON if on else art.MUTED)
        sw = self.get_string_width(st)
        self.text(R - sw, y + 11.6, st)
        art.leaf_icon(self, R - sw - 6.2, y + 7.4, 5.0, on)
        art.ikat_band(self, L, y + 15.6, 46, 1.5, colors=(art.TURQ, art.LAPIS), notch=art.IVORY)
        self.set_y(y + 22.5)

    def heading(self, title, size=12.5, color=art.LAPIS, space_before=3.0):
        self.need(14)
        self.set_y(self.get_y() + space_before)
        y = self.get_y()
        self.font(size, "b", color)
        self.text(L, y + size * 0.3528 * 0.85, title)
        self.set_y(y + size * 0.3528 + 3.2)

    def empty(self, text=None):
        self.need(16)
        y = self.get_y()
        self.card(L, y, W, 13, fill=art.tint(art.SURFACE_ALT, 0.5, art.IVORY), stroke=art.LEAF_OFF, dash=True)
        art.leaf_icon(self, L + 4.5, y + 3.6, 5.8, False)
        self.font(9, "sb", art.MUTED)
        self.text(L + 13, y + 8, text or self.t["empty"])
        self.set_y(y + 17)

    # ---------------------------------------------------------------- kartochkalar
    def stat_cards(self, cards: list[dict], cols=4, h=31.0, gap=4.0):
        """cards: [{value, label, sub?, src}] — katta raqam, ostida nomi, pastda kichik manba izohi."""
        if not cards:
            return
        cw = (W - gap * (cols - 1)) / cols
        rows = (len(cards) + cols - 1) // cols
        self.need(rows * (h + gap))
        y0 = self.get_y()
        for i, c in enumerate(cards):
            x = L + (i % cols) * (cw + gap)
            y = y0 + (i // cols) * (h + gap)
            self.card(x, y, cw, h)
            vsize = 15.0
            self.font(vsize, "b", art.TEXT)
            while vsize > 9.5 and self.get_string_width(c["value"]) > cw - 7:
                vsize -= 0.5
                self.font(vsize, "b", art.TEXT)
            self.text(x + 3.6, y + 8.8, c["value"])
            yy = self.lines(x + 3.6, y + 13.6, self.wrap(c["label"], cw - 7, 7.6)[:2], 7.6, 3.3, color=art.MUTED)
            if c.get("sub"):
                self.lines(x + 3.6, yy + 0.4, self.wrap(c["sub"], cw - 7, 7, "sb")[:1], 7, 3.2, "sb", art.LAPIS)
            src = self.wrap(c.get("src") or "", cw - 7, 5.9)[:2]
            self.set_draw_color(*art.tint(art.BORDER, 0.7))
            self.set_line_width(0.15)
            self.line(x + 3.6, y + h - 3.2 - len(src) * 2.6 - 0.4, x + cw - 3.6, y + h - 3.2 - len(src) * 2.6 - 0.4)
            self.lines(x + 3.6, y + h - 1.4 - (len(src) - 1) * 2.6 - 1.4, src, 5.9, 2.6, color=art.MUTED)
        self.set_y(y0 + rows * (h + gap))

    # ---------------------------------------------------------------- jadval (xarajat)
    def cost_table(self, title, rows, total=None):
        cols = (86.0, 34.0, 54.0)
        x1, x2 = L + cols[0], L + cols[0] + cols[1]

        def head():
            y = self.get_y()
            self.font(6.4, "sb", art.MUTED)
            self.set_char_spacing(0.6)
            self.text(L + 2, y + 3, self.t["item"].upper())
            amt = self.t["amount"].upper()
            self.text(x2 - 2 - self.get_string_width(amt) - 0.6 * len(amt), y + 3, amt)
            self.text(x2 + 3, y + 3, self.t["src"].upper())
            self.set_char_spacing(0)
            self.set_draw_color(*art.LAPIS)
            self.set_line_width(0.35)
            self.line(L, y + 5, R, y + 5)
            self.set_y(y + 5)

        self.need(24)
        self.font(10.5, "b", art.LAPIS)
        y = self.get_y()
        self.text(L, y + 4, title)
        self.set_y(y + 6.5)
        head()
        for r in rows:
            lab = self.wrap(r["label"], cols[0] - 4, 8.6)
            note = self.wrap(r.get("note") or "", cols[0] - 4, 7)
            src = r.get("source")
            if isinstance(src, list):
                s = "; ".join(f"{x.get('title', '')[:60]} {x.get('article', '')}" for x in src if x)
            elif isinstance(src, dict):
                s = f"{src.get('title', '')} {src.get('detail', '')}"
            else:
                s = ""
            sl = self.wrap(s.strip(), cols[2] - 5, 6.2)
            h = max(len(lab) * 4.0 + len(note) * 3.2, 4.6 + len(sl) * 2.7) + 4.2
            if self.get_y() + h > self.page_break_trigger:
                self.add_page()
                head()
            y = self.get_y()
            yy = self.lines(L + 2, y + 4.6, lab, 8.6, 4.0)
            self.lines(L + 2, yy, note, 7, 3.2, color=art.MUTED)
            amt = fmt_num(r["amount"]) if r.get("amount") is not None else "—"
            self.font(9, "sb", art.TEXT if r.get("amount") is not None else art.MUTED)
            self.text(x2 - 2 - self.get_string_width(amt), y + 4.6, amt)
            self.pill(x2 + 3, y + 1.6, r.get("tag_label") or "", TAG_COLORS.get(r.get("tag"), art.MUTED))
            self.lines(x2 + 3, y + 8.3, sl, 6.2, 2.7, color=art.MUTED)
            self.set_draw_color(*art.BORDER)
            self.set_line_width(0.2)
            self.line(L, y + h, R, y + h)
            self.set_y(y + h)
        if total is not None:
            self.need(9)
            y = self.get_y()
            self.set_fill_color(*art.tint(art.MINT, 1.0))
            self.rect(L, y + 0.4, W, 7.2, style="F")
            self.font(9.2, "b", art.TEXT)
            self.text(L + 2, y + 5.2, self.t["total"])
            amt = fmt_num(total)
            self.text(x2 - 2 - self.get_string_width(amt), y + 5.2, amt)
            self.set_draw_color(*art.LAPIS)
            self.set_line_width(0.35)
            self.line(L, y + 7.6, R, y + 7.6)
            self.set_y(y + 8)
        self.set_y(self.get_y() + 5)

    # ---------------------------------------------------------------- grafik: xarajat tarkibi
    def composition(self, result):
        t = self.t
        groups_i = [("fees", t["g_fees"]), ("premises", t["g_premises"]), ("equip", t["g_equip"])]
        groups_m = [("rent", t["g_rent"]), ("salary", t["g_salary"]), ("other", t["g_other"])]

        def gi(key):
            return "fees" if key.startswith("fee") else "premises" if key in ("buy", "renovation") else "equip"

        def gm(key):
            return key if key in ("rent", "salary") else "other"

        bars = []
        for label, rows, groups, fn, tot in ((t["initial"], result.get("initial") or [], groups_i, gi, "initial"),
                                             (t["monthly"], result.get("monthly") or [], groups_m, gm, "monthly")):
            vals = {g: 0.0 for g, _ in groups}
            for r in rows:
                if r.get("amount"):
                    vals[fn(r.get("key", ""))] += float(r["amount"])
            total = sum(vals.values())
            if total > 0:
                bars.append((label, groups, vals, total))
        # tarkib yo'q (har ustunda bitta bo'lak) — grafik kerak emas, jadval yetarli
        if not bars or all(sum(1 for g, _ in b[1] if b[2][g] > 0) < 2 for b in bars):
            return
        hh = 12 + len(bars) * 21
        self.need(hh + 4)
        y0 = self.get_y()
        self.card(L, y0, W, hh)
        self.font(9.5, "b", art.LAPIS)
        self.text(L + 4, y0 + 6.6, t["chart"])
        y = y0 + 12
        bx, bw = L + 46, W - 50
        for label, groups, vals, total in bars:
            self.font(8.4, "sb", art.TEXT)
            self.text(L + 4, y + 3.6, label)
            self.font(7.4, "r", art.MUTED)
            self.text(L + 4, y + 7.4, f"{fmt_num(total)} {t['sum']}")
            # 100% chiziqli ustun: bo'laklar orasida 0,7 mm oq bo'shliq
            xs = bx
            parts = [(g, n, vals[g]) for g, n in groups if vals[g] > 0]
            gap = 0.7
            avail = bw - gap * (len(parts) - 1)
            for j, (g, _n, v) in enumerate(parts):
                wv = max(0.8, avail * v / total)
                ci = [gg for gg, _ in groups].index(g)
                self.set_fill_color(*art.CHART[ci])
                corners = []
                if j == 0:
                    corners += ["TOP_LEFT", "BOTTOM_LEFT"]
                if j == len(parts) - 1:
                    corners += ["TOP_RIGHT", "BOTTOM_RIGHT"]
                if corners:
                    self.rect(xs, y + 0.8, wv, 6, style="F", round_corners=corners, corner_radius=1.2)
                else:
                    self.rect(xs, y + 0.8, wv, 6, style="F")
                xs += wv + gap
            # izoh (legend): rang belgisi + nomi + summa (ulushi) — rang yagona belgi bo'lib qolmaydi
            lx, ly = bx, y + 12
            for g, n in groups:
                if vals[g] <= 0:
                    continue
                ci = [gg for gg, _ in groups].index(g)
                txt = f"{n} — {fmt_num(vals[g])} ({round(100 * vals[g] / total)}%)"
                self.font(6.9, "r", art.TEXT)
                tw = self.get_string_width(txt) + 8
                if lx + tw > bx + bw:
                    lx, ly = bx, ly + 4
                self.set_fill_color(*art.CHART[ci])
                self.rect(lx, ly - 2.3, 2.6, 2.6, style="F", round_corners=True, corner_radius=0.5)
                self.text(lx + 3.6, ly, txt)
                lx += tw
            y += 21
        self.set_y(y0 + hh + 5)

    # ---------------------------------------------------------------- litsenziya ro'yxati
    def checklist(self, items):
        done_n = sum(1 for it in items if it.get("done"))
        self.font(7.6, "r", art.MUTED)
        y = self.get_y()
        self.need(8)
        self.text(L, y + 3, self.t["lic_hint"])
        prog = self.t["lic_progress"].format(n=len(items), d=done_n)
        self.font(7.6, "sb", art.LEAF_ON if done_n else art.MUTED)
        self.text(R - self.get_string_width(prog), y + 3, prog)
        self.set_y(y + 6.5)
        tw = W - 7 - 27
        for it in items:
            tl = self.wrap(it.get("title", ""), tw, 8.6)
            crit = bool(it.get("critical"))
            h = 3.4 + len(tl) * 3.9 + (3.8 if crit else 0) + 3.2
            self.need(h)
            y = self.get_y()
            art.checkbox(self, L, y + 2.0, 4.0)
            self.font(6.4, "r", art.MUTED)
            self.text(L + 7, y + 3.4, it.get("article", ""))
            yy = self.lines(L + 7, y + 7.4, tl, 8.6, 3.9)
            if crit:
                art.poly(self, [(L + 8.2, yy - 1.9), (L + 9.3, yy - 0.8), (L + 8.2, yy + 0.3), (L + 7.1, yy - 0.8)], fill=art.TERRA)
                self.font(6.6, "sb", art.TERRA_TXT)
                self.text(L + 10.6, yy, self.t["lic_crit"])
            if it.get("done"):
                txt = self.t["lic_done"]
                self.font(6.8, "sb", art.LEAF_ON)
                wv = self.get_string_width(txt)
                art.check_mark(self, R - wv - 4.6, y + 1.4, 3.6)
                self.text(R - wv, y + 4.2, txt)
            self.set_draw_color(*art.tint(art.BORDER, 0.8, art.IVORY))
            self.set_line_width(0.18)
            self.line(L + 7, y + h, R, y + h)
            self.set_y(y + h)
        self.set_y(self.get_y() + 3)

    # ---------------------------------------------------------------- guruhlar (chip)
    def chips(self, names):
        x, y = L, self.get_y()
        self.need(9)
        for n in names:
            self.font(8.2, "sb", art.PRIMARY)
            w = self.get_string_width(n) + 6
            if x + w > R:
                x, y = L, y + 8
            self.set_fill_color(*art.tint(art.TURQ, 0.12))
            self.rect(x, y, w, 6.2, style="F", round_corners=True, corner_radius=3.1)
            self.text(x + 3, y + 4.25, n)
            x += w + 2.5
        self.set_y(y + 10)

    # ---------------------------------------------------------------- eslatmalar
    def note_box(self, title, items: list[str], accent=art.SAFFRON):
        body = [self.wrap(s, W - 12, 7.8) for s in items]
        h = 9 + sum(len(b) * 3.7 + 1.2 for b in body) + 2
        self.need(h + 3)
        y = self.get_y()
        self.card(L, y, W, h)
        self.set_fill_color(*accent)
        self.rect(L, y, 1.4, h, style="F", round_corners=["TOP_LEFT", "BOTTOM_LEFT"], corner_radius=1.4)
        self.font(8.6, "b", art.TEXT)
        self.text(L + 5, y + 5.6, title)
        yy = y + 10.2
        for b in body:
            yy = self.lines(L + 5, yy, b, 7.8, 3.7) + 1.2
        self.set_y(y + h + 4)


# ==================================================================== yig'ish
def _src_list(result):
    srcs = []
    for r in result.get("initial", []) + result.get("monthly", []) + result.get("references", []):
        s = r.get("source")
        for x in (s if isinstance(s, list) else [s] if s else []):
            if x and x.get("url") and x["url"] not in [y.get("url") for y in srcs]:
                srcs.append(x)
    return srcs


def _location_cards(t, st, loc):
    yr = (lambda y: t["year"].format(y=int(y)) if y else "")
    cards = [
        {"value": fmt_num(st.get("population")), "label": t["pop"], "src": f"{t['src_siat']} #246, {yr(st.get('population_year'))}"},
        {"value": str(st.get("pharmacies_count")), "label": t["ph"], "src": t["src_ph"]},
        {"value": fmt_num(st.get("pharmacies_per_10k")), "label": t["per"],
         "sub": f"{t['rper']}: {fmt_num(st.get('region_per_10k'))}", "src": t["src_calc"]},
        {"value": f"{fmt_num(st.get('hospitals'))} / {fmt_num(st.get('polyclinics'))}", "label": t["hosp"],
         "src": f"{t['src_siat']} #1418, #1362, {yr(st.get('hospitals_year'))}"},
    ]
    return cards


def _map_legend(pdf: _Doc, x, y, w, info, nb, label):
    t = pdf.t
    yy = y + 1
    if label:
        pdf.font(6.4, "sb", art.MUTED)
        pdf.text(x, yy + 2.5, t["label"].upper())
        yy = pdf.lines(x, yy + 6.6, pdf.wrap(label, w, 8.6, "sb")[:3], 8.6, 3.9, "sb") + 2.5
    lat, lon = info["point"]
    pdf.font(6.4, "sb", art.MUTED)
    pdf.text(x, yy + 2.5, t["map_point"].upper())
    pdf.font(8, "r", art.TEXT)
    pdf.text(x, yy + 6.6, f"{lat:.5f}, {lon:.5f}".replace(".", ","))
    yy += 12
    if nb:
        for key, rad, txt, col, dash in (("500", 500, t["r500"], art.PRIMARY, None), ("1000", 1000, t["r1000"], art.LAPIS, (1.0, 0.7))):
            art.circle(pdf, x + 2.4, yy + 1.4, 2.2, fill=art.TURQ if rad == 500 else art.LAPIS,
                       fill_op=0.13 if rad == 500 else 0.06, stroke=col, lw=0.4, dash=dash)
            pdf.font(8, "sb", art.TEXT)
            pdf.text(x + 7, yy + 2.6, txt)
            h = nb["health"][key]
            pdf.font(7.6, "r", art.TEXT)
            pdf.text(x + 7, yy + 6.4, t["n_ph"].format(n=nb["pharmacies"][key]))
            pdf.text(x + 7, yy + 10.0, t["n_h"].format(n=h["hospital"] + h["clinic"]))
            yy += 15
    pdf.set_draw_color(*art.BORDER)
    pdf.set_line_width(0.2)
    pdf.line(x, yy, x + w, yy)
    yy += 4
    pdf_map._ph_dot(pdf, x + 2.4, yy)
    pdf.lines(x + 6, yy + 1.1, pdf.wrap(t["map_ph"], w - 6, 6.8)[:2], 6.8, 3.0, color=art.MUTED)
    yy += 7.5
    pdf_map._health_mark(pdf, x + 2.4, yy)
    pdf.lines(x + 6, yy + 1.1, pdf.wrap(t["map_h"], w - 6, 6.8)[:2], 6.8, 3.0, color=art.MUTED)
    yy += 7
    pdf.font(5.9, "r", art.MUTED)
    pdf.lines(x, yy + 1.5, pdf.wrap(f"{t['src']}: {t['src_geo']}; {t['src_osm']}", w, 5.9), 5.9, 2.6, color=art.MUTED)


def _place(pdf: _Doc, plan, st, loc):
    t = pdf.t
    if not st and not plan.get("label"):
        pdf.empty()
        return
    if st:
        pdf.stat_cards(_location_cards(t, st, loc))
    info = plan.get("map") or {}
    nb = loc.get("nearby")
    if info.get("point"):
        mh = 92.0
        pdf.need(mh + 6)
        y = pdf.get_y()
        mw = 116.0
        pdf_map.draw_point_map(pdf, L, y, mw, mh, info, pdf.fnt, t)
        _map_legend(pdf, L + mw + 5, y, W - mw - 5, info, nb, plan.get("label"))
        pdf.set_y(y + mh + 5)
    else:
        if plan.get("label"):
            pdf.para(f"{t['label']}: {plan['label']}", 9, 4.4, "sb")
        if info.get("polygon"):
            mh = 70.0
            pdf.need(mh + 6)
            y = pdf.get_y()
            pdf_map.draw_district_map(pdf, L, y, W, mh, info, pdf.fnt, t)
            pdf.set_y(y + mh + 5)


def _cap(v: str) -> str:
    return v[:1].upper() + v[1:] if v else v


def _building_cards(t, plan) -> list[dict]:
    b = plan.get("building") or {}
    cards = []
    if b.get("type"):
        cards.append({"value": _cap(t.get("b_" + b["type"], b["type"])), "label": t["b_type"], "src": t["src_user"]})
    if b.get("area_m2"):
        cards.append({"value": f"{fmt_num(b['area_m2'])} m²", "label": t["b_area"], "src": t["src_user"]})
    if b.get("rent_month"):
        cards.append({"value": fmt_num(b["rent_month"]), "label": f"{t['b_rent_m']}, {t['sum']}", "src": t["src_user"]})
    if b.get("buy_price"):
        cards.append({"value": fmt_num(b["buy_price"]), "label": f"{t['b_buy_p']}, {t['sum']}", "src": t["src_user"]})
    if plan.get("staff"):
        cards.append({"value": fmt_num(plan["staff"]), "label": t["staff"], "src": t["src_user"]})
    if plan.get("budget"):
        cards.append({"value": fmt_num(plan["budget"]), "label": f"{t['budget']}, {t['sum']}", "src": t["src_user"]})
    return cards


def _cols(n: int) -> int:
    return n if n <= 5 else 3


def _building(pdf: _Doc, plan):
    cards = _building_cards(pdf.t, plan)
    if not cards:
        pdf.empty()
        return
    pdf.stat_cards(cards, cols=max(3, _cols(len(cards))), h=27)


def _cost_block(pdf: _Doc, result, plan_mode: bool):
    t = pdf.t
    if not result.get("initial") and not result.get("monthly"):
        if plan_mode:
            pdf.empty()
    else:
        totals = result.get("totals") or {}
        cards = []
        if result.get("initial"):
            cards.append({"value": fmt_num(totals.get("initial")), "label": f"{t['initial']}, {t['sum']}",
                          "src": f"{t['total']}: " + ", ".join(sorted({r.get('tag_label') or '' for r in result['initial'] if r.get('amount') is not None}))})
        if result.get("monthly"):
            cards.append({"value": fmt_num(totals.get("monthly")), "label": f"{t['monthly']}, {t['sum']}",
                          "src": f"{t['total']}: " + ", ".join(sorted({r.get('tag_label') or '' for r in result['monthly'] if r.get('amount') is not None}))})
        pdf.stat_cards(cards, cols=2, h=25)
        pdf.composition(result)
    if result.get("initial"):
        pdf.cost_table(t["initial"], result["initial"], result["totals"]["initial"])
    if result.get("monthly"):
        pdf.cost_table(t["monthly"], result["monthly"], result["totals"]["monthly"])
    if result.get("references"):
        pdf.cost_table(t["refs"], result["references"])
    if result.get("warnings"):
        items = []
        for w in result["warnings"]:
            s = w.get("source") or {}
            items.append(f"• {w['text']}" + (f" ({s.get('title', '')[:70]}, {s.get('article', '')})" if s else ""))
        pdf.note_box(t["warn"], items)
    if result.get("missing"):
        pdf.para(f"{t['missing']}: " + ", ".join(result["missing"]), 8, 4, color=art.MUTED)
        pdf.set_y(pdf.get_y() + 2)


def _stock(pdf: _Doc, result):
    t = pdf.t
    stock = next((r.get("detail") for r in result.get("initial", []) if r["key"] == "stock"), None)
    if not stock:
        return
    pdf.heading(t["stock"], 10.5)
    cur = None
    for g in stock:
        if g["group_name"] != cur:
            cur = g["group_name"]
            pdf.need(16)
            y = pdf.get_y() + 1.5
            pdf.font(8, "sb", art.LAPIS)
            pdf.text(L, y + 2.8, cur)
            pdf.set_draw_color(*art.BORDER)
            pdf.set_line_width(0.2)
            pdf.line(L, y + 4.4, R, y + 4.4)
            pdf.set_y(y + 5.4)
        main = f"{g['mnn']} — mediana {fmt_num(g['median_wholesale_uzs'])} × {g['qty']} = {fmt_num(g['sum_uzs'])}"
        sub = f"{g['packages']} qadoq; qatorlar: {', '.join(map(str, g['source_rows'][:8]))}…"
        pdf.need(8)
        y = pdf.get_y()
        art.circle(pdf, L + 1.2, y + 2.2, 0.5, fill=art.TURQ)
        pdf.font(7.8, "r", art.TEXT)
        pdf.text(L + 3.5, y + 3.2, main)
        pdf.font(6.3, "r", art.MUTED)
        pdf.text(L + 3.5, y + 6.2, sub)
        pdf.set_y(y + 7.6)
    pdf.set_y(pdf.get_y() + 2)


def _sources_height(pdf: _Doc, result) -> float:
    h = 0.0
    for i, x in enumerate(_src_list(result), 1):
        head = f"{i}. {x.get('title', '')} {x.get('article', '') or x.get('detail', '')}".strip()
        h += len(pdf.wrap(head, W - 2, 7.8, "sb")) * 3.7 + len(pdf.wrap(x["url"], W - 6, 7)) * 3.3 + 2
    disc = pdf.t["disclaimer"] + " © OpenStreetMap contributors; siat.stat.uz (CC BY 4.0); lex.uz."
    return h + 3 + len(pdf.wrap(disc, W, 7.8)) * 3.9 + 2


def _sources(pdf: _Doc, result):
    t = pdf.t
    srcs = _src_list(result)
    disc = t["disclaimer"] + " © OpenStreetMap contributors; siat.stat.uz (CC BY 4.0); lex.uz."
    disc_h = len(pdf.wrap(disc, W, 7.8)) * 3.9 + 4
    if srcs:
        for i, x in enumerate(srcs, 1):
            head = f"{i}. {x.get('title', '')} {x.get('article', '') or x.get('detail', '')}".strip()
            hl = pdf.wrap(head, W - 2, 7.8, "sb")
            ul = pdf.wrap(x["url"], W - 6, 7)
            # oxirgi manba izoh bilan birga ko'chadi — izoh yolg'iz sahifada qolmasin
            pdf.need(len(hl) * 3.7 + len(ul) * 3.3 + 2.5 + (disc_h if i == len(srcs) else 0))
            y = pdf.get_y() + 3
            y = pdf.lines(L, y, hl, 7.8, 3.7, "sb")
            y = pdf.lines(L + 4, y, ul, 7, 3.3, color=art.LAPIS)
            pdf.set_y(y - 1)
        pdf.set_y(pdf.get_y() + 3)
    pdf.para(disc, 7.8, 3.9, color=art.MUTED)


def _cover(pdf: _Doc, plan, st, result):
    t, m = pdf.t, pdf.meta
    pdf.add_page()
    # burchakda: hujjat raqami va sana (muhrdagi bilan bir xil)
    if m.get("doc_no"):
        s = f"{t['doc']} № {m['doc_no']}"
        pdf.font(7.4, "sb", art.LAPIS)
        pdf.text(R - pdf.get_string_width(s), 11.5, s)
    pdf.font(7, "r", art.MUTED)
    pdf.text(R - pdf.get_string_width(m["date"]), 15.2, m["date"])
    art.islimi_border(pdf, L, 19, W, 10.0)
    art.logo(pdf, 105 - 17, 56, 34)
    pdf.font(33, "b", art.LAPIS)
    pdf.text(105 - pdf.get_string_width(t["cover_title"]) / 2, 116, t["cover_title"])
    pdf.font(9.5, "sb", art.PRIMARY)
    pdf.set_char_spacing(2.4)
    sw = pdf.get_string_width(t["cover_sub"])
    pdf.text(105 - sw / 2 + 1.2, 125, t["cover_sub"])
    pdf.set_char_spacing(0)
    art.divider(pdf, 105, 133, 72)
    loc = result.get("location") or {}
    stl = (loc.get("stats") or {}) or st
    place = ", ".join(x for x in [stl.get("region"), stl.get("district"), (result.get("inputs") or {}).get("address")] if x)
    rows = []
    if m.get("owner"):
        rows.append((t["owner"], m["owner"]))
    rows.append((t["place"], place or "—"))
    if plan.get("label"):
        rows.append((t["label"], plan["label"]))
    rows.append((t["made"], m["date"]))
    y = 146
    for lab, val in rows:
        pdf.font(6.6, "sb", art.MUTED)
        pdf.set_char_spacing(1.0)
        lw = pdf.get_string_width(lab.upper())
        pdf.text(105 - lw / 2, y, lab.upper())
        pdf.set_char_spacing(0)
        vl = pdf.wrap(val, 150, 12.5)[:2]
        y = pdf.lines(105 - 75, y + 5.8, vl, 12.5, 5.4, align="C", w=150) + 4.2
    art.girih_field(pdf, 0, 214, 210, 64, tile=17.5, op_top=0.035, op_bottom=0.08)


def _toc_renderer(plan_filled):
    def render_toc(pdf: _Doc, outline):
        t = pdf.t
        pdf.resync()
        y = pdf.get_y()
        pdf.font(20, "b", art.LAPIS)
        pdf.text(L, y + 9, t["toc"])
        art.ikat_band(pdf, L, y + 12.6, 46, 1.5, colors=(art.TURQ, art.LAPIS), notch=art.IVORY)
        n = sum(1 for f in plan_filled if f)
        pdf.font(9.5, "sb", art.TEXT)
        line = t["ready"].format(n=n)
        pdf.text(L, y + 22, line)
        lx = L + pdf.get_string_width(line) + 4
        for f in plan_filled:
            art.leaf_icon(pdf, lx, y + 17.6, 5.4, f)
            lx += 6.4
        y += 31
        names = [t["s_place"], t["s_building"], t["s_license"], t["s_cost"], t["s_assort"]]
        descs = [t["d_place"], t["d_building"], t["d_license"], t["d_cost"], t["d_assort"]]
        entries = [(names[i], descs[i], plan_filled[i], pdf.sec_pages.get(SECTION_IDS[i]), i + 1) for i in range(5)]
        entries.append((t["toc_end"], "", None, pdf.sec_pages.get("end"), None))
        for name, desc, on, page, num in entries:
            pdf.set_draw_color(*art.BORDER)
            pdf.set_line_width(0.2)
            pdf.line(L, y, R, y)
            if on is None:
                art.girih_star(pdf, L + 4, y + 8, 2.6, art.TURQ, fill=False, lw=0.35)
            else:
                art.leaf_icon(pdf, L + 0.6, y + 4.4, 7.2, on)
            title = f"{num}. {name}" if num else name
            pdf.font(12.5, "sb", art.TEXT)
            pdf.text(L + 12, y + 7.6, title)
            tw = pdf.get_string_width(title)
            if desc:
                pdf.font(7.6, "r", art.MUTED)
                pdf.text(L + 12, y + 12.4, desc)
            if on is not None:
                st = t["st_on"] if on else t["st_off"]
                pdf.font(6.8, "sb", art.LEAF_ON if on else art.MUTED)
                pdf.text(L + 12 + tw + 3, y + 7.4, st)
                tw += pdf.get_string_width(st) + 3
            ps = str(page or "")
            pdf.font(12.5, "sb", art.LAPIS)
            pw = pdf.get_string_width(ps)
            pdf.text(R - pw, y + 7.6, ps)
            # nuqtali yo'lak
            dx = L + 12 + tw + 4
            while dx < R - pw - 3:
                art.circle(pdf, dx, y + 7.0, 0.22, fill=art.tint(art.MUTED, 0.45))
                dx += 1.8
            if page:
                pdf.link(L, y, W, 15, pdf.add_link(page=page))
            y += 16.5
        pdf.line(L, y, R, y)
        y += 7
        art.leaf_icon(pdf, L, y - 3.6, 4.6, True)
        pdf.font(7.4, "r", art.MUTED)
        pdf.text(L + 6.2, y, t["legend_on"])
        x2 = L + 6.2 + pdf.get_string_width(t["legend_on"]) + 8
        art.leaf_icon(pdf, x2, y - 3.6, 4.6, False)
        pdf.text(x2 + 6.2, y, t["legend_off"])

    return render_toc


def _closing(pdf: _Doc, filled):
    """Oxirgi sahifa pasti: o'sish novdasi, imzo joyi, Novda AI muhri, QR kod va izoh."""
    t, m = pdf.t, pdf.meta
    block_h = CLOSING_H
    if pdf.get_y() + block_h > pdf.page_break_trigger:
        pdf.add_page()
    y0 = pdf.page_break_trigger - block_h + 4
    art.divider(pdf, 105, y0 + 1, 150)
    n = sum(1 for f in filled if f)
    sh = 27.0
    art.seedling(pdf, 105 - sh * 100 / 110 / 2, y0 + 5, sh, filled)
    line = t["ready"].format(n=n)
    pdf.font(9.6, "sb", art.TEXT)
    pdf.text(105 - pdf.get_string_width(line) / 2, y0 + 37.5, line)
    yb = y0 + 46
    # imzo joyi (muhrning chap tomonida)
    pdf.font(7.6, "r", art.MUTED)
    pdf.text(L, yb + 13, f"{t['sign']}:")
    pdf.set_draw_color(*art.TEXT)
    pdf.set_line_width(0.3)
    pdf.line(L, yb + 22, L + 58, yb + 22)
    pdf.text(L, yb + 32, f"{t['date_l']}:")
    pdf.line(L, yb + 41, L + 9, yb + 41)
    pdf.line(L + 12, yb + 41, L + 21, yb + 41)
    pdf.line(L + 24, yb + 41, L + 38, yb + 41)
    pdf.font(7.6, "r", art.TEXT)
    pdf.text(L + 9.8, yb + 40.6, ".")
    pdf.text(L + 21.8, yb + 40.6, ".")
    # muhr
    art.seal(pdf, 105, yb + 24, 21.5, doc_no=m.get("doc_no") or "NV-—", date_s=m["date"], ring_text=t["ring"],
             font=pdf.fnt["b"], seed=m.get("doc_no") or m["date"])
    # QR kod
    if m.get("qr_url"):
        qs = 27.0
        qx = R - qs
        art.qr(pdf, qx, yb + 5, qs, m["qr_url"])
        cap = pdf.wrap(t["qr_cap"], 38, 6.4)
        pdf.lines(qx - 5.5, yb + 36, cap, 6.4, 2.9, color=art.MUTED, align="C", w=qs + 11)
    # izoh
    pdf.lines(L + 22, yb + 53.5, pdf.wrap(t["seal_note"], W - 44, 7.2), 7.2, 3.4, color=art.MUTED, align="C", w=W - 44)
    pdf.set_y(pdf.page_break_trigger)


def render(result: dict, lang: str = "uz", plan: dict | None = None) -> bytes:
    """result — xarajat hisobi (cost.calculate natijasi). plan berilsa — "Dorixona pasporti" (biznes reja):
    plan = {"label", "building": {...}, "staff", "budget", "checklist": [{article, title, done, critical}],
            "license_doc": {title, url}, "groups": [nomlar], "notes",
            ixtiyoriy: "owner" (OneID'dagi ism), "doc_no", "date", "qr_url", "filled": [5 ta bool], "map": {...}}."""
    pdf = _build(result, lang, plan, None)
    total = pdf.pages_count
    pdf = _build(result, lang, plan, total)
    return bytes(pdf.output())


def _build(result: dict, lang: str, plan: dict | None, total: int | None) -> _Doc:
    t = TXT["ru" if lang == "ru" else "uz"]
    loc = result.get("location") or {}
    st = loc.get("stats") or {}
    plan_mode = plan is not None
    meta = {"date": (plan or {}).get("date") or time.strftime("%d.%m.%Y"),
            "doc_no": (plan or {}).get("doc_no"), "qr_url": (plan or {}).get("qr_url"), "owner": (plan or {}).get("owner")}
    pdf = _Doc(t, "plan" if plan_mode else "cost", meta)
    pdf.total_pages = total

    if plan_mode:
        filled = list((plan.get("filled") or [False] * 5))[:5]
        filled += [False] * (5 - len(filled))
        _cover(pdf, plan, st, result)
        pdf.add_page()
        pdf.insert_toc_placeholder(_toc_renderer(filled), pages=1)
        # 1. Joy
        pdf.section("place", 1, filled[0], t["s_place"], force_new=False)
        _place(pdf, plan, st, loc)
        # 2. Bino
        nb_cards = len(_building_cards(t, plan))
        rows = (nb_cards + max(3, _cols(nb_cards)) - 1) // max(3, _cols(nb_cards)) if nb_cards else 0
        pdf.section("building", 2, filled[1], t["s_building"], min_space=30 + max(17, rows * 31))
        _building(pdf, plan)
        # 3. Litsenziya
        pdf.section("license", 3, filled[2], t["s_license"], min_space=90)
        doc = plan.get("license_doc") or {}
        if doc.get("title"):
            pdf.need(14)
            y = pdf.get_y()
            dl = pdf.wrap(doc["title"], W - 10, 7.8, "sb")[:2]
            h = 5 + len(dl) * 3.6 + 4
            pdf.card(L, y, W, h, fill=art.tint(art.LAPIS, 0.05))
            yy = pdf.lines(L + 4, y + 5, dl, 7.8, 3.6, "sb", art.LAPIS)
            pdf.lines(L + 4, yy + 0.2, [doc.get("url", "")], 6.8, 3, color=art.MUTED)
            pdf.set_y(y + h + 4)
        if plan.get("checklist"):
            pdf.checklist(plan["checklist"])
        elif not doc.get("title"):
            pdf.empty()
        # 4. Xarajatlar
        pdf.section("cost", 4, filled[3], t["s_cost"], min_space=95)
        _cost_block(pdf, result, True)
        # 5. Assortiment
        pdf.section("assort", 5, filled[4], t["s_assort"], min_space=60)
        groups = plan.get("groups") or []
        if groups:
            pdf.font(7.4, "sb", art.MUTED)
            pdf.text(L, pdf.get_y() + 2.5, t["groups"].upper())
            pdf.set_y(pdf.get_y() + 5)
            pdf.chips(groups)
        else:
            pdf.empty()
        if plan.get("notes"):
            pdf.para(f"{t['notes']}: {plan['notes']}", 8.5, 4.2)
        _stock(pdf, result)
        # manbalar + muhr: sig'sa — shu sahifada, sig'masa — ikkalasi birga yangi oxirgi sahifada
        if pdf.get_y() + 3 + 14 + _sources_height(pdf, result) + CLOSING_H > pdf.page_break_trigger:
            pdf.add_page()
        pdf.set_y(pdf.get_y() + 3)
        pdf.start_section(t["sources"])
        pdf.sec_pages["end"] = pdf.page_no()
        pdf.heading(t["sources"], 14, space_before=2)
        _sources(pdf, result)
        _closing(pdf, filled)
    else:
        # xarajat hisobi (pasportsiz): ixcham sarlavha + xarajat + joy ko'rsatkichlari + manbalar
        pdf.add_page()
        art.logo(pdf, L, 10, 13)
        pdf.font(9.5, "sb", art.LAPIS)
        pdf.text(L + 16, 18.2, "Novda AI")
        pdf.font(17, "b", art.TEXT)
        title_lines = pdf.wrap(t["title"], W, 17, "b")
        yy = pdf.lines(L, 36, title_lines, 17, 7.6, "b")
        art.ikat_band(pdf, L, yy - 3.2, 46, 1.5, colors=(art.TURQ, art.LAPIS), notch=art.IVORY)
        place = ", ".join(x for x in [st.get("region"), st.get("district"), (result.get("inputs") or {}).get("address")] if x)
        pdf.font(8, "r", art.MUTED)
        pdf.text(L, yy + 3.4, f"{t['made']}: {meta['date']}   {t['place']}: {place or '—'}")
        pdf.set_y(yy + 9)
        _cost_block(pdf, result, False)
        _stock(pdf, result)
        if st:
            pdf.heading(t["loc"], 12)
            cards = _location_cards(t, st, loc)
            nb = loc.get("nearby")
            if nb:
                h5, h1 = nb["health"]["500"], nb["health"]["1000"]
                cards.append({"value": f"{nb['pharmacies']['500']} / {nb['pharmacies']['1000']}", "label": t["near"], "src": t["src_geo"]})
                cards.append({"value": f"{h5['hospital'] + h5['clinic']} / {h1['hospital'] + h1['clinic']}", "label": t["nearh"],
                              "src": t["src_osm"]})
            pdf.stat_cards(cards, cols=3)
        pdf.heading(t["sources"], 12)
        _sources(pdf, result)
    return pdf
