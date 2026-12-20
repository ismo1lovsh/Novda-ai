import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# Testlar tarmoqqa chiqmaydi (xarita foni faqat keshdan) va PDF hujjat nusxalarini haqiqiy data/ ichiga yozmaydi.
os.environ["NOVDA_MAP_TILES"] = "0"
os.environ["NOVDA_DOCS_DIR"] = tempfile.mkdtemp(prefix="novda-docs-")
# Xarita testlari .env'dagi haqiqiy Yandex kalitiga bog'liq bo'lmasin (kerak joyda monkeypatch bilan beriladi)
os.environ["YANDEX_MAPS_API_KEY"] = ""
os.environ.pop("YANDEX_MAPS_LANG", None)

from app.store import Store  # noqa: E402


@pytest.fixture(scope="session")
def store():
    return Store.load()


@pytest.fixture(scope="session")
def engine(store):
    from app.pipeline.answer import Engine
    return Engine(store, writer=TemplateOnlyWriter())


class TemplateOnlyWriter:
    """Kalitsiz rejim: Claude chaqirilmaydi, javob shablondan."""
    available = False


class FakeWriter:
    """Claude o'rniga: oldindan berilgan matnlarni oqim qilib qaytaradi (grounding testlari uchun)."""

    def __init__(self, drafts: list[str]):
        self.drafts = list(drafts)
        self.calls = 0
        self.available = True

    async def stream(self, system, user, max_tokens=900):
        text = self.drafts[min(self.calls, len(self.drafts) - 1)]
        self.calls += 1
        for i in range(0, len(text), 7):
            await asyncio.sleep(0)
            yield text[i:i + 7]

    async def complete(self, system, user, max_tokens=900):
        out = []
        async for t in self.stream(system, user, max_tokens):
            out.append(t)
        return "".join(out)


def run(coro):
    return asyncio.run(coro)
