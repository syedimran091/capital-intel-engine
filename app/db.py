import json
from collections.abc import Iterator

from sqlalchemy import JSON, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.config import get_settings

settings = get_settings()
IS_POSTGRES = settings.database_url.startswith("postgresql")

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class EmbeddingType(TypeDecorator):
    """pgvector on Postgres, JSON text everywhere else (tests, local sqlite)."""

    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(settings.embedding_dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value, dialect):
        if value is None or dialect.name == "postgresql":
            return value
        return json.loads(json.dumps(list(value)))

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return list(value)


def init_db() -> None:
    from app import models  # noqa: F401  (register tables)

    if IS_POSTGRES:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
