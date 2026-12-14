from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session, init_db
from app.events import Publisher
from app.models import Investor, Source
from app.schemas import InvestorOut, SearchHit, SourceIn, SourceOut
from app.services import get_or_create_source, load_investor, search, to_out

publisher = Publisher()
Db = Annotated[Session, Depends(get_session)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    await publisher.start()
    yield
    await publisher.stop()


app = FastAPI(title="Capital Intelligence Engine", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "kafka": publisher.enabled}


@app.post("/sources", response_model=list[SourceOut], status_code=202)
async def add_sources(body: SourceIn, db: Db):
    """Queue URLs for ingestion. Goes through Kafka when it's on, straight to Celery otherwise."""
    out = []
    for url in map(str, body.urls):
        if publisher.enabled:
            await publisher.discovered(url)
            src = get_or_create_source(db, url)
        else:
            from app.worker import process_source_task

            src = get_or_create_source(db, url)
            src.status = "queued"
            db.commit()
            process_source_task.delay(src.id)
        out.append(SourceOut.model_validate(src, from_attributes=True))
    db.commit()
    return out


@app.get("/sources", response_model=list[SourceOut])
def list_sources(db: Db, status: str | None = None):
    q = select(Source).order_by(Source.id.desc()).limit(200)
    if status:
        q = q.where(Source.status == status)
    return [SourceOut.model_validate(s, from_attributes=True) for s in db.scalars(q)]


@app.get("/investors", response_model=list[InvestorOut])
def list_investors(db: Db, limit: Annotated[int, Query(le=200)] = 50):
    ids = db.scalars(select(Investor.id).order_by(Investor.name).limit(limit)).all()
    return [to_out(load_investor(db, i)) for i in ids]


@app.get("/investors/{investor_id}", response_model=InvestorOut)
def get_investor(investor_id: int, db: Db):
    inv = load_investor(db, investor_id)
    if inv is None:
        raise HTTPException(404, "investor not found")
    return to_out(inv)


@app.get("/search", response_model=list[SearchHit])
def semantic_search(db: Db, q: Annotated[str, Query(min_length=2)], limit: Annotated[int, Query(le=50)] = 10):
    return search(db, q, limit)
