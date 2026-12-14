"""Kafka is the front door for new URLs.

Anything can publish to `cie.sources.discovered` (the API, the Lambda scheduler,
a crawler). The consumer de-duplicates, stores the Source row and hands the
heavy work to Celery. Keeping Kafka in front means discovery and processing
scale separately and we can replay the topic after a bad deploy.
"""

import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from app.config import get_settings
from app.db import SessionLocal, init_db
from app.services import get_or_create_source

TOPIC_DISCOVERED = "cie.sources.discovered"
log = logging.getLogger(__name__)


class Publisher:
    def __init__(self) -> None:
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        s = get_settings()
        if not s.kafka_enabled:
            return
        self._producer = AIOKafkaProducer(
            bootstrap_servers=s.kafka_bootstrap,
            value_serializer=lambda v: json.dumps(v).encode(),
            acks="all",
            enable_idempotence=True,
        )
        await self._producer.start()

    async def stop(self) -> None:
        if self._producer:
            await self._producer.stop()

    @property
    def enabled(self) -> bool:
        return self._producer is not None

    async def discovered(self, url: str) -> None:
        assert self._producer, "Kafka disabled"
        await self._producer.send_and_wait(TOPIC_DISCOVERED, {"url": url}, key=url.encode())


def handle_discovered(url: str, enqueue) -> int:
    with SessionLocal() as db:
        src = get_or_create_source(db, url)
        src.status = "queued"
        db.commit()
        enqueue(src.id)
        return src.id


async def consume_forever() -> None:
    from app.worker import process_source_task

    init_db()
    s = get_settings()
    consumer = AIOKafkaConsumer(
        TOPIC_DISCOVERED,
        bootstrap_servers=s.kafka_bootstrap,
        group_id="cie-discovery",
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda b: json.loads(b),
    )
    await consumer.start()
    try:
        async for msg in consumer:
            try:
                handle_discovered(msg.value["url"], process_source_task.delay)
            except Exception:
                log.exception("failed to handle %s", msg.value)
            await consumer.commit()  # at-least-once; the Source upsert makes repeats harmless
    finally:
        await consumer.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(consume_forever())
