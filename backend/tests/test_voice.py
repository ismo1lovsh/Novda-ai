"""VoiceLab provayderi: so'rov shakli rasmiy hujjatga mosligini tekshiradi (tarmoqsiz, MockTransport)."""
import asyncio
import json

import httpx
import pytest

from app.voice import provider as prov
from app.voice.voicelab import VoiceLabProvider, voicelab_ready
from app.voice.provider import VoiceUnavailable


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("VOICELAB_API_KEY", "test-key-not-real")
    monkeypatch.delenv("VOICELAB_BASE_URL", raising=False)
    monkeypatch.delenv("VOICELAB_MEDIA_BASE", raising=False)
    prov.reset_provider()
    yield
    prov.reset_provider()


def test_not_configured_without_key(monkeypatch):
    monkeypatch.delenv("VOICELAB_API_KEY", raising=False)
    prov.reset_provider()
    ok, reason = voicelab_ready()
    assert not ok and "VOICELAB_API_KEY" in reason
    st = prov.get_provider().status()
    assert st.available is False
    with pytest.raises(VoiceUnavailable):
        run(prov.get_provider().stt(b"x", "audio/m4a", "uz"))
    prov.reset_provider()


def test_stt_request_shape(key):
    seen = {}

    def handler(req: httpx.Request):
        seen["url"] = str(req.url)
        seen["key"] = req.headers.get("x-api-key")
        seen["ctype"] = req.headers.get("content-type", "")
        seen["body"] = req.content
        return httpx.Response(200, json={"id": 1, "transcript": "Metformin narxi qancha", "duration": 2.1})

    p = VoiceLabProvider(transport=httpx.MockTransport(handler))
    text = run(p.stt(b"FAKEAUDIO", "audio/m4a", "uz"))
    assert text == "Metformin narxi qancha"
    assert seen["url"] == "https://back.aisha.group/api/v1/stt/post/"
    assert seen["key"] == "test-key-not-real"
    assert seen["ctype"].startswith("multipart/form-data")
    body = seen["body"].decode("latin-1")
    assert 'name="audio"; filename="novda-voice.m4a"' in body
    assert 'name="language"' in body and "\r\n\r\nuz\r\n" in body
    assert 'name="has_diarization"' in body


def test_stt_rejects_unsupported_format(key):
    p = VoiceLabProvider(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"transcript": "x"})))
    with pytest.raises(VoiceUnavailable):
        run(p.stt(b"x", "audio/webm;codecs=opus", "uz"))


def test_tts_flow(key):
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        if req.method == "POST":
            return httpx.Response(201, json={"audio_path": "/media/tts_audios/abc.wav"})
        return httpx.Response(200, content=b"RIFFxxxxWAVE", headers={"content-type": "audio/wav"})

    p = VoiceLabProvider(transport=httpx.MockTransport(handler))
    audio, mime = run(p.tts("Assalomu alaykum", "uz"))
    assert audio.startswith(b"RIFF") and mime == "audio/wav"
    post, get = calls
    assert str(post.url) == "https://back.aisha.group/api/v1/tts/post/"
    body = post.content.decode("utf-8")
    assert post.headers["content-type"].startswith("multipart/form-data")
    for field, value in (("transcript", "Assalomu alaykum"), ("language", "uz"), ("model", "Gulnoza"), ("mood", "Neutral")):
        assert f'name="{field}"' in body and value in body
    assert str(get.url) == "https://back.aisha.group/media/tts_audios/abc.wav"


def test_tts_ru_has_no_uz_model(key):
    calls = []

    def handler(req):
        calls.append(req)
        if req.method == "POST":
            return httpx.Response(201, json={"audio_path": "https://cdn.example/x.wav"})
        return httpx.Response(200, content=b"RIFF", headers={"content-type": "audio/wav"})

    p = VoiceLabProvider(transport=httpx.MockTransport(handler))
    run(p.tts("Здравствуйте", "ru"))
    body = calls[0].content.decode("utf-8")
    assert 'name="model"' not in body and 'name="mood"' not in body
    assert str(calls[1].url) == "https://cdn.example/x.wav"


def test_errors_are_clear(key):
    p = VoiceLabProvider(transport=httpx.MockTransport(lambda r: httpx.Response(402, json={"detail": "balance"})))
    with pytest.raises(VoiceUnavailable, match="balans"):
        run(p.tts("salom", "uz"))
    p = VoiceLabProvider(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    with pytest.raises(VoiceUnavailable, match="kaliti"):
        run(p.stt(b"x", "audio/mpeg", "uz"))


def test_key_never_in_error_text(key):
    p = VoiceLabProvider(transport=httpx.MockTransport(lambda r: httpx.Response(500, text="oops")))
    with pytest.raises(VoiceUnavailable) as e:
        run(p.tts("salom", "uz"))
    assert "test-key-not-real" not in str(e.value)
    assert "test-key-not-real" not in json.dumps(prov.get_provider().status().__dict__)
