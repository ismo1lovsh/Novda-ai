"""Tashqi saytlarga hurmat bilan murojaat qiluvchi HTTP yordamchi.

- Umumiy User-Agent (shaxsiy ma'lumotsiz).
- Har bir xost uchun so'rovlar orasida minimal pauza.
- Javoblar data/raw/ ostida keshlanadi: bir marta yuklangan sahifa qayta so'ralmaydi.
- DATA_MODE=offline bo'lsa, faqat keshdan o'qiydi.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.config import settings

USER_AGENT = "NovdaAI-OpenDataBot/0.1 (open data hackathon prototype; contact via project README)"

# xost -> minimal pauza (soniya)
HOST_DELAY = {
    "lex.uz": 1.5,
    "nominatim.openstreetmap.org": 1.1,
    "overpass-api.de": 5.0,
    "api.siat.stat.uz": 1.0,
}
_last_call: dict[str, float] = {}


class OfflineError(RuntimeError):
    pass


def _wait(host: str) -> None:
    delay = HOST_DELAY.get(host, 1.0)
    last = _last_call.get(host, 0.0)
    gap = time.monotonic() - last
    if gap < delay:
        time.sleep(delay - gap)
    _last_call[host] = time.monotonic()


def cache_path(url: str, subdir: str, suffix: str = "") -> Path:
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    d = settings.raw_dir / subdir
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{h}{suffix}"


def fetch(
    url: str,
    subdir: str,
    *,
    method: str = "GET",
    data: dict | None = None,
    params: dict | None = None,
    suffix: str = ".bin",
    timeout: float = 120.0,
    retries: int = 3,
    force: bool = False,
    validate=None,
) -> bytes:
    """URL'ni yuklaydi (yoki keshdan qaytaradi).

    validate(body) -> bool: False bo'lsa javob keshga yozilmaydi va qayta urinib ko'riladi.
    """
    key = url
    if params:
        key += "?" + json.dumps(params, sort_keys=True, ensure_ascii=False)
    if data:
        key += "#" + json.dumps(data, sort_keys=True, ensure_ascii=False)
    path = cache_path(key, subdir, suffix)
    meta = path.with_suffix(path.suffix + ".meta.json")
    if path.exists() and not force:
        return path.read_bytes()
    if settings.data_mode == "offline":
        raise OfflineError(f"offline rejim: keshda yo'q: {url}")

    host = urlparse(url).netloc
    last_exc: Exception | None = None
    for attempt in range(retries):
        _wait(host)
        try:
            with httpx.Client(
                headers={"User-Agent": USER_AGENT, "Accept-Language": "uz,ru;q=0.8,en;q=0.5"},
                follow_redirects=True,
                timeout=timeout,
            ) as client:
                if method == "POST":
                    r = client.post(url, data=data, params=params)
                else:
                    r = client.get(url, params=params)
            if r.status_code == 429 or r.status_code >= 500:
                raise httpx.HTTPStatusError(f"{r.status_code}", request=r.request, response=r)
            r.raise_for_status()
            body = r.content
            if validate is not None and not validate(body):
                raise httpx.StreamError(f"javob tekshiruvdan o'tmadi ({len(body)} bayt)")
            path.write_bytes(body)
            meta.write_text(
                json.dumps(
                    {
                        "url": str(r.url),
                        "status": r.status_code,
                        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                        "content_type": r.headers.get("content-type"),
                        "bytes": len(body),
                    },
                    ensure_ascii=False,
                    indent=1,
                ),
                encoding="utf-8",
            )
            return body
        except (httpx.HTTPError, httpx.StreamError) as exc:  # noqa: PERF203
            last_exc = exc
            time.sleep(min(30, 3 * (attempt + 1) ** 2))
    raise RuntimeError(f"yuklab bo'lmadi: {url}: {last_exc}")


def fetched_at(url_key_path: Path) -> str | None:
    meta = url_key_path.with_suffix(url_key_path.suffix + ".meta.json")
    if meta.exists():
        return json.loads(meta.read_text(encoding="utf-8")).get("fetched_at")
    return None


def fetch_json(url: str, subdir: str, **kw) -> object:
    return json.loads(fetch(url, subdir, suffix=".json", **kw).decode("utf-8"))
