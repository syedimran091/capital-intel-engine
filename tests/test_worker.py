from unittest.mock import patch

from app.events import handle_discovered
from app.ingest.fetch import html_to_page
from app.models import Investor, Source
from app.worker import celery_app, process_source_task
from tests.fixtures import PAGE_A


def test_kafka_message_to_celery_to_db(db):
    """Simulates the consumer: a discovered URL becomes a Source row and a Celery
    job that fetches, extracts and stores the investor."""
    celery_app.conf.task_always_eager = True
    with patch("app.pipeline.fetch", lambda url: html_to_page(url, PAGE_A)):
        sid = handle_discovered("https://a.test/monsoon", process_source_task.delay)

    db.expire_all()
    assert db.get(Source, sid).status == "extracted"
    assert db.query(Investor).filter_by(slug="monsoon-ventures").one().embedding is not None


def test_discovering_same_url_twice_keeps_one_source(db):
    calls = []
    handle_discovered("https://a.test/x", calls.append)
    handle_discovered("https://a.test/x", calls.append)
    assert db.query(Source).count() == 1
    assert len(calls) == 2  # re-queued for a refresh, not duplicated
