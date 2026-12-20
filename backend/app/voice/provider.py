"""Ovoz interfeysi: nutqni matnga (STT) va matnni nutqqa (TTS) aylantirish.

Provayder almashtiriladigan qilib yozilgan. Kalit yoki rasmiy API hujjati bo'lmasa — `NotConfigured`:
ovoz tugmasi o'chadi, matnli chat ishlashda davom etadi.
"""
from __future__ import annotations

from dataclasses import dataclass


class VoiceUnavailable(RuntimeError):
    pass


@dataclass
class VoiceStatus:
    provider: str
    available: bool
    reason: str = ""


class VoiceProvider:
    name = "base"

    def status(self) -> VoiceStatus:
        raise NotImplementedError

    async def stt(self, audio: bytes, mime: str, lang: str) -> str:
        raise NotImplementedError

    async def tts(self, text: str, lang: str) -> tuple[bytes, str]:
        """Qaytaradi: (audio baytlari, MIME turi)."""
        raise NotImplementedError


class NotConfigured(VoiceProvider):
    name = "none"

    def __init__(self, reason: str):
        self.reason = reason

    def status(self) -> VoiceStatus:
        return VoiceStatus(self.name, False, self.reason)

    async def stt(self, audio: bytes, mime: str, lang: str) -> str:
        raise VoiceUnavailable(self.reason)

    async def tts(self, text: str, lang: str) -> tuple[bytes, str]:
        raise VoiceUnavailable(self.reason)


_provider: VoiceProvider | None = None


def get_provider() -> VoiceProvider:
    global _provider
    if _provider is None:
        from app.config import settings
        if settings.data_mode == "offline":
            _provider = NotConfigured("offline rejim: ovoz xizmati internet talab qiladi")
            return _provider
        try:
            from app.voice.voicelab import VoiceLabProvider, voicelab_ready
            ok, reason = voicelab_ready()
            _provider = VoiceLabProvider() if ok else NotConfigured(reason)
        except ImportError:
            _provider = NotConfigured("voicelab moduli yo'q")
    return _provider


def reset_provider() -> None:
    global _provider
    _provider = None
