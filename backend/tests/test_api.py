"""API: asosiy endpointlar, kreditlar, SSE oqimi."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    from app.config import settings
    from app.services import credits
    test_db = settings.cache_dir / "credits_test.sqlite"
    if test_db.exists():
        test_db.unlink()
    credits.DB = test_db
    from app import main
    from app.llm import writer
    writer.__class__.available = property(lambda self: False)  # testda Claude chaqirilmaydi
    with TestClient(main.app) as c:
        yield c


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] and j["rows"]["pharmacies"] == 8065


def test_chat_sync_and_credits(client):
    dev = "test-" + uuid.uuid4().hex[:12]
    r = client.get("/api/credits", params={"device_id": dev})
    assert r.json()["balance"] == 50 and r.json()["tariff"] == "nihol"
    r = client.post("/api/chat/sync", json={"message": "metformin narxi qancha?", "device_id": dev})
    j = r.json()
    assert j["meta"]["intent"] == "price"
    assert "156" in j["text"]
    assert j["sources"]
    assert client.get("/api/credits", params={"device_id": dev}).json()["balance"] == 49


def test_chat_stream_sse(client):
    with client.stream("POST", "/api/chat", json={"message": "Urgut tumanida dorixona ochsam bo'ladimi?"}) as r:
        types = []
        for line in r.iter_lines():
            if line.startswith("data: "):
                types.append(json.loads(line[6:])["type"])
    assert types[0] == "meta" and "card" in types and "delta" in types and types[-1] == "done"
    assert "sources" in types


def test_no_credits(client):
    dev = "test-" + uuid.uuid4().hex[:12]
    from app.services import credits
    credits.get(dev)
    credits.charge(dev, 50)
    r = client.post("/api/chat/sync", json={"message": "metformin narxi", "device_id": dev})
    assert r.json()["error"]["code"] == "no_credits"


def test_cost_requires_tariff_then_demo(client):
    dev = "test-" + uuid.uuid4().hex[:12]
    body = {"device_id": dev, "district_id": "urgut|tuman|Samarqand", "building": "rent", "rent_month": 5000000,
            "staff_count": 2, "salary": 3500000, "groups": ["pain"], "qty_per_item": 10}
    assert client.post("/api/cost/calc", json=body).status_code == 402
    r = client.post("/api/credits/demo-activate", json={"device_id": dev, "tariff": "novda"})
    assert r.json()["tariff"] == "novda" and r.json()["balance"] == 1000
    r = client.post("/api/cost/calc", json=body)
    assert r.status_code == 200
    assert r.json()["credits"]["balance"] == 990
    r = client.post("/api/cost/pdf", json=body)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


def test_map_points_and_districts(client):
    r = client.get("/api/map/points", params={"bbox": "66.85,39.60,67.10,39.72", "layers": "pharmacies,health"})
    j = r.json()
    assert "pharmacies" in j and "health" in j and len(j["health"]) > 0
    r = client.get("/api/map/districts", params={"region": "Samarqand"})
    assert len(r.json()["features"]) >= 14


def test_law_article(client):
    r = client.get("/api/laws/article", params={"doc_key": "licensing_unified", "article": "29-ilova, 9-band"})
    j = r.json()
    assert "Litsenziya talablari" in j["text"] and j["url"].startswith("https://lex.uz/")


def test_voice_status_reports_missing(client):
    j = client.get("/api/voice/status").json()
    assert "available" in j
