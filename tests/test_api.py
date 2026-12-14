from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.pipeline import process_source
from app.services import get_or_create_source
from tests.fixtures import PAGE_A


def test_health():
    with TestClient(app) as c:
        assert c.get("/health").json() == {"ok": True, "kafka": False}


def test_add_sources_enqueues_celery_task():
    with TestClient(app) as c, patch("app.worker.process_source_task.delay") as delay:
        r = c.post("/sources", json={"urls": ["https://a.test/monsoon"]})
        assert r.status_code == 202
        assert r.json()[0]["status"] == "queued"
        delay.assert_called_once()


def test_investor_endpoints(db):
    src = get_or_create_source(db, "https://a.test/monsoon")
    db.commit()
    [inv_id] = process_source(db, src.id, html=PAGE_A)
    with TestClient(app) as c:
        body = c.get(f"/investors/{inv_id}").json()
        assert body["fields"]["stage_focus"]["value"] == "Pre-seed, Seed"
        assert c.get("/search", params={"q": "seed climate"}).json()[0]["id"] == inv_id
        assert c.get("/investors/999").status_code == 404
