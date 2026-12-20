"""VoiceLab provayderi (o'zbek tili STT/TTS) — "Aisha AI by VoiceLab" API.

Rasmiy hujjat (2026-12-19 da o'qildi):
  https://aisha.group/llms-api.txt, https://aisha.group/en/api-documentation
  Kalitlar: https://voicelab.uz/app
  - Asosiy manzil: https://back.aisha.group ; autentifikatsiya: `X-Api-Key: <kalit>` sarlavhasi.
  - STT (qisqa audio, sinxron): POST /api/v1/stt/post/  multipart: audio (mp3/wav/ogg/m4a), language (uz|en|ru),
    has_diarization="false"  ->  200 JSON, matn `transcript` maydonida.
  - TTS (sinxron): POST /api/v1/tts/post/  multipart: transcript (<=1000 belgi), language (uz|en|ru),
    uz uchun model="Gulnoza", mood (Neutral|Cheerful|Happy|Sad)  ->  201 JSON {"audio_path": "/media/....wav"}.
    Hujjatda audio_path qanday yuklab olinishi yozilmagan; nisbiy yo'l asosiy manzilga qo'shiladi (taxmin —
    kalit qo'yilgach birinchi so'rovda tekshiriladi, kerak bo'lsa VOICELAB_MEDIA_BASE bilan o'zgartiriladi).

Kalit faqat VOICELAB_API_KEY muhit o'zgaruvchisidan olinadi va hech qachon logga yozilmaydi.
"""
from __future__ import annotations

import logging
import os

import httpx

from app.voice.provider import VoiceProvider, VoiceStatus, VoiceUnavailable

log = logging.getLogger("novda.voice")

BASE_URL = "https://back.aisha.group"
STT_PATH = "/api/v1/stt/post/"
TTS_PATH = "/api/v1/tts/post/"
STT_FORMATS = {  # hujjatda: mp3, wav, ogg, m4a
    "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav",
    "audio/ogg": "ogg", "audio/m4a": "m4a", "audio/x-m4a": "m4a", "audio/mp4": "m4a", "audio/aac": "m4a",
}
TTS_MAX_CHARS = 1000
LANGS = {"uz", "en", "ru"}


def _key() -> str:
    return os.environ.get("VOICELAB_API_KEY", "").strip()


def voicelab_ready() -> tuple[bool, str]:
    if not _key():
        return False, "VOICELAB_API_KEY o'rnatilmagan"
    return True, ""


def _err(status: int) -> VoiceUnavailable:
    if status in (401, 403):
        return VoiceUnavailable("VoiceLab kaliti qabul qilinmadi (401/403)")
    if status == 402:
        return VoiceUnavailable("VoiceLab balansi yetarli emas (402)")
    if status == 503:
        return VoiceUnavailable("VoiceLab xizmati vaqtincha ishlamayapti (503)")
    return VoiceUnavailable(f"VoiceLab xatosi: HTTP {status}")


class VoiceLabProvider(VoiceProvider):
    name = "voicelab"

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self.base = os.environ.get("VOICELAB_BASE_URL", BASE_URL).rstrip("/")
        self.media_base = os.environ.get("VOICELAB_MEDIA_BASE", self.base).rstrip("/")
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0), transport=self._transport,
                                 headers={"X-Api-Key": _key(), "Accept-Language": "uz"})

    def status(self) -> VoiceStatus:
        ok, reason = voicelab_ready()
        return VoiceStatus(self.name, ok, reason)

    async def stt(self, audio: bytes, mime: str, lang: str) -> str:
        mime = (mime or "").split(";")[0].strip().lower()
        ext = STT_FORMATS.get(mime)
        if ext is None:
            raise VoiceUnavailable(f"Audio formati qo'llab-quvvatlanmaydi ({mime or 'noma`lum'}): mp3, wav, ogg yoki m4a kerak")
        language = lang if lang in LANGS else "uz"
        async with self._client() as c:
            try:
                r = await c.post(self.base + STT_PATH,
                                 files={"audio": (f"novda-voice.{ext}", audio, mime)},
                                 data={"language": language, "has_diarization": "false"})
            except httpx.HTTPError as e:
                raise VoiceUnavailable(f"VoiceLab bilan aloqa yo'q: {type(e).__name__}") from e
        if r.status_code != 200:
            raise _err(r.status_code)
        text = (r.json() or {}).get("transcript") or ""
        if not text.strip():
            raise VoiceUnavailable("Nutq aniqlanmadi — qaytadan gapiring")
        return text.strip()

    async def tts(self, text: str, lang: str) -> tuple[bytes, str]:
        language = lang if lang in LANGS else "uz"
        data = {"transcript": text[:TTS_MAX_CHARS], "language": language}
        if language == "uz":
            data.update({"model": "Gulnoza", "mood": "Neutral"})
        async with self._client() as c:
            try:
                # hujjatdagi curl --form kabi multipart (fayl nomisiz maydonlar)
                r = await c.post(self.base + TTS_PATH, files={k: (None, v) for k, v in data.items()})
                if r.status_code not in (200, 201):
                    raise _err(r.status_code)
                path = (r.json() or {}).get("audio_path") or ""
                if not path:
                    raise VoiceUnavailable("VoiceLab audio manzilini qaytarmadi")
                url = path if path.startswith("http") else self.media_base + "/" + path.lstrip("/")
                a = await c.get(url)
            except httpx.HTTPError as e:
                raise VoiceUnavailable(f"VoiceLab bilan aloqa yo'q: {type(e).__name__}") from e
        if a.status_code != 200 or not a.content:
            raise _err(a.status_code)
        mime = a.headers.get("content-type", "audio/wav").split(";")[0]
        return a.content, mime if mime.startswith("audio/") else "audio/wav"
