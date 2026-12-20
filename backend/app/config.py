"""Novda AI sozlamalari — hammasi bitta joyda.

Kalitlar faqat muhit o'zgaruvchisidan (.env) o'qiladi va hech qachon logga yozilmaydi.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
load_dotenv(ROOT_DIR / ".env", override=False)


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Tariff:
    id: str
    name: str
    price_uzs: int
    monthly_credits: int
    features: tuple[str, ...]  # i18n kalitlari (ilovada tarjima qilinadi)
    allows: frozenset[str]     # ruxsat etilgan imkoniyatlar


@dataclass
class Settings:
    # --- Claude ---
    # Modelni shu yerdan (yoki .env'dagi NOVDA_MODEL'dan) almashtiring.
    model: str = field(default_factory=lambda: _env("NOVDA_MODEL", "claude-sonnet-5-5"))
    llm_max_tokens: int = 4000
    llm_effort: str = "low"  # chat uchun tez javob
    # Claude rad etsa (refusal) server o'zi boshqa modelda qayta urinadi (server-side fallback, beta)
    llm_fallbacks: bool = field(default_factory=lambda: _env("NOVDA_FALLBACKS", "1") != "0")

    # --- Ma'lumot ---
    data_mode: str = field(default_factory=lambda: _env("DATA_MODE", "online").lower())
    data_dir: Path = BACKEND_DIR / "data"
    port: int = field(default_factory=lambda: int(_env("NOVDA_PORT", "8000") or 8000))

    # --- Kredit narxlari (har bir amal necha kredit) ---
    credit_costs: dict = field(
        default_factory=lambda: {
            "simple": 1,        # narx, qisqa ma'lumot, joy, uzr
            "law_deep": 3,      # bir nechta hujjat va moddalar bo'yicha chuqur tahlil
            "voice": 1,         # ovozli savol-javob uchun qo'shimcha
            "cost_report": 10,  # xarajat va joy hisobi (to'liq hisobot)
            "pdf": 5,           # PDF hisobot
        }
    )
    topup_credits: int = 100
    topup_price_uzs: int = 15000
    # Demo rejim (xakaton): to'lov tizimi ulanmaguncha tarifni sinov uchun yoqish mumkin
    demo_mode: bool = field(default_factory=lambda: _env("NOVDA_DEMO", "1") != "0")
    # Ilovaning ochiq manzili — PDF'dagi QR kod shu manzilga olib boradi (serverga chiqqanda .env'da almashtiriladi)
    app_public_url: str = field(default_factory=lambda: _env("APP_PUBLIC_URL", "http://localhost:8081"))
    # Yandex xarita tili: uz_UZ Yandex ro'yxatida yo'q (ru_RU, en_US, en_RU, tr_TR, uk_UA ...)
    yandex_maps_lang: str = field(default_factory=lambda: _env("YANDEX_MAPS_LANG", "ru_RU"))

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def db_path(self) -> Path:
        return Path(_env("NOVDA_DB", str(self.data_dir / "novda.duckdb")))

    @property
    def anthropic_key_present(self) -> bool:
        return bool(_env("ANTHROPIC_API_KEY"))

    @property
    def voicelab_key_present(self) -> bool:
        return bool(_env("VOICELAB_API_KEY"))

    @property
    def yandex_maps_key(self) -> str:
        """Yandex JS API kaliti (faqat .env'dan; logga yozilmaydi)."""
        return _env("YANDEX_MAPS_API_KEY")


TARIFFS: dict[str, Tariff] = {
    "nihol": Tariff(
        id="nihol",
        name="Nihol",
        price_uzs=0,
        monthly_credits=50,
        features=("tariff.f.prices", "tariff.f.short_law", "tariff.f.text_chat"),
        allows=frozenset({"simple", "law_short"}),
    ),
    "novda": Tariff(
        id="novda",
        name="Novda",
        price_uzs=99000,
        monthly_credits=1000,
        features=(
            "tariff.f.everything_nihol",
            "tariff.f.deep_law",
            "tariff.f.cost_calc",
            "tariff.f.voice",
            "tariff.f.pdf",
        ),
        allows=frozenset({"simple", "law_short", "law_deep", "cost_report", "voice", "pdf"}),
    ),
    "chinor": Tariff(
        id="chinor",
        name="Chinor",
        price_uzs=299000,
        monthly_credits=5000,
        features=(
            "tariff.f.everything_novda",
            "tariff.f.compare_sites",
            "tariff.f.priority",
            "tariff.f.extended_reports",
            "tariff.f.pos_integration",
        ),
        allows=frozenset(
            {"simple", "law_short", "law_deep", "cost_report", "voice", "pdf", "compare", "priority"}
        ),
    ),
}

settings = Settings()
for _d in (settings.data_dir, settings.raw_dir, settings.cache_dir):
    _d.mkdir(parents=True, exist_ok=True)
