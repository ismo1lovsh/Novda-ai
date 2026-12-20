"""Claude bilan ishlash: faqat berilgan faktlardan javob matnini yozadi (oqim bilan).

Kalit faqat ANTHROPIC_API_KEY muhit o'zgaruvchisidan olinadi (SDK o'zi o'qiydi), logga yozilmaydi.
Kalit bo'lmasa `available=False` — javoblar shablon asosida yoziladi.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

from app.config import settings

log = logging.getLogger("novda.llm")

LANG_NAME = {"uz": "Uzbek (Latin script)", "uz-cyrl": "Uzbek (Cyrillic script)", "ru": "Russian"}

SYSTEM = """You are Novda AI, a consultant for people who want to open or run a pharmacy business in Uzbekistan.
You write the final answer ONLY from the FACTS block you receive. These rules are absolute:
1. Every number, price, count, date, year, article/band/annex number, document title and drug name you write must appear in FACTS with the same digits. Do not calculate new numbers (no sums, differences, percentages, averages) and do not round them differently. Write numbers exactly as in FACTS (spaces between thousands, comma for decimals).
2. If FACTS do not cover part of the question, say plainly for that part: "{no_data}". Never guess, never use outside knowledge, never invent laws, dates or prices.
3. Never give medical advice (what to take, dosage, treatment, diagnosis).
4. Do not write a list of sources or links: the app shows a "Manbalar" (sources) block under your answer.
5. Write in {language}. Short plain sentences. You may use **bold** for key figures. No headings, no tables, no emojis.
6. When you rely on a legal text, name the document and the article/band, and quote the exact words from FACTS inside «».
7. Location questions: advisory tone — the numbers show the picture, the decision is the user's.
"""

VOICE_RULE = "\n8. This answer will be read aloud: at most 2 short sentences, no markdown, no lists, round nothing."


class WriterError(RuntimeError):
    pass


class Writer:
    def __init__(self) -> None:
        self._client = None

    @property
    def available(self) -> bool:
        # offline rejimda (sahnada internet yo'q) Claude'ga urinmaymiz — darhol shablon javob
        return settings.anthropic_key_present and settings.data_mode != "offline"

    def _get(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.AsyncAnthropic(max_retries=2, timeout=60.0)
        return self._client

    def _kwargs(self, system: str, user: str, max_tokens: int) -> dict:
        kw = {
            "model": settings.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": settings.llm_effort},
        }
        if settings.model.startswith("claude-sonnet-5-5"):
            kw["thinking"] = {"type": "between_tools"}  # oddiy matn yozish: fikrlash bosqichisiz, tezroq
        return kw

    @staticmethod
    def build_prompt(question: str, intent: str, lang: str, facts: list, hint: str, voice: bool = False,
                     no_data: str = "") -> tuple[str, str]:
        system = SYSTEM.format(language=LANG_NAME.get(lang, LANG_NAME["uz"]), no_data=no_data)
        if voice:
            system += VOICE_RULE
        lines = "\n".join(f"[{f.id}] {f.text}" for f in facts)
        user = f"QUESTION: {question}\nINTENT: {intent}\nGUIDE: {hint}\n\nFACTS:\n{lines}\n\nWrite the answer now."
        return system, user

    async def stream(self, system: str, user: str, max_tokens: int = 900) -> AsyncIterator[str]:
        import anthropic
        try:
            async with self._get().messages.stream(**self._kwargs(system, user, max_tokens)) as s:
                async for text in s.text_stream:
                    yield text
        except anthropic.APIStatusError as e:
            log.warning("Claude xatosi: %s %s", e.status_code, getattr(e, "type", ""))
            raise WriterError(f"api_status_{e.status_code}") from e
        except anthropic.APIConnectionError as e:
            log.warning("Claude ulanish xatosi")
            raise WriterError("api_connection") from e
        except anthropic.AnthropicError as e:
            log.warning("Claude SDK xatosi: %s", type(e).__name__)
            raise WriterError("sdk_error") from e

    async def complete(self, system: str, user: str, max_tokens: int = 900) -> str:
        parts = []
        async for t in self.stream(system, user, max_tokens):
            parts.append(t)
        return "".join(parts)


writer = Writer()
