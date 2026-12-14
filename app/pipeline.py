"""The ingestion steps as plain functions, so Celery tasks, the Kafka consumer
and tests all run the same code."""

import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import get_settings
from app.ingest.extract import extract
from app.ingest.fetch import Page, fetch, html_to_page
from app.models import Source
from app.services import refresh_embedding, save_extraction
from app.summarize import summarize

log = logging.getLogger(__name__)


def process_page(db: Session, source: Source, page: Page) -> list[int]:
    if source.content_hash == page.sha256 and source.status == "extracted":
        log.info("unchanged content, skipping %s", source.url)
        return []
    result = extract(page)
    confidence = 0.9 if get_settings().llm_provider != "fake" else 0.6
    investors = save_extraction(db, source, result, confidence)
    for inv in investors:
        db.refresh(inv, ["facts"])
        refresh_embedding(db, inv)
        inv.summary = summarize(inv)
    source.status = "extracted"
    source.content_hash = page.sha256
    source.fetched_at = datetime.now(UTC)
    source.error = None
    db.commit()
    return [i.id for i in investors]


def process_source(db: Session, source_id: int, html: str | None = None) -> list[int]:
    source = db.get(Source, source_id)
    if source is None:
        raise LookupError(f"source {source_id} not found")
    try:
        page = html_to_page(source.url, html) if html is not None else fetch(source.url)
        return process_page(db, source, page)
    except Exception as exc:  # recorded on the row so the API can show why
        db.rollback()
        source = db.get(Source, source_id)
        source.status = "failed"
        source.error = f"{type(exc).__name__}: {exc}"[:2000]
        db.commit()
        raise
