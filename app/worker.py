"""Celery workers. Redis is the broker and result backend.

Run:  celery -A app.worker worker -l info -c 4
"""

from celery import Celery

from app.config import get_settings
from app.db import SessionLocal, init_db
from app.pipeline import process_source

s = get_settings()
celery_app = Celery("cie", broker=s.redis_url, backend=s.redis_url)
celery_app.conf.update(
    task_acks_late=True,  # a crashed worker hands the job back instead of losing it
    worker_prefetch_multiplier=1,
    task_default_rate_limit="30/m",  # be polite to the sites we fetch
    task_routes={"cie.process_source": {"queue": "ingest"}},
)


@celery_app.on_after_configure.connect
def _setup(**_):
    init_db()


@celery_app.task(
    name="cie.process_source",
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=5,
)
def process_source_task(source_id: int) -> list[int]:
    with SessionLocal() as db:
        return process_source(db, source_id)
