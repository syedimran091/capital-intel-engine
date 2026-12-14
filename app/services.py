"""Storing facts with provenance and picking the value we show for each field.

Rule for a field with several candidate values:
  1. more independent sources agreeing beats fewer,
  2. then higher extractor confidence,
  3. then the most recently observed.
Every value we show carries the list of source URLs behind it.
"""

import re
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import Float, select
from sqlalchemy.orm import Session, selectinload

from app import embeddings
from app.db import IS_POSTGRES
from app.models import Fact, Investor, Source
from app.schemas import FIELDS, ExtractedPage, FieldValue, InvestorOut, SearchHit


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def get_or_create_source(db: Session, url: str) -> Source:
    src = db.scalar(select(Source).where(Source.url == url))
    if src is None:
        src = Source(url=url)
        db.add(src)
        db.flush()
    return src


def _values(inv_field) -> list[str]:
    if inv_field is None:
        return []
    if isinstance(inv_field, list):
        return [v for v in inv_field if v]
    return [inv_field]


def save_extraction(db: Session, source: Source, page: ExtractedPage, confidence: float) -> list[Investor]:
    touched: list[Investor] = []
    for rec in page.investors:
        slug = slugify(rec.name)
        if not slug:
            continue
        inv = db.scalar(select(Investor).where(Investor.slug == slug))
        if inv is None:
            inv = Investor(name=rec.name.strip(), slug=slug)
            db.add(inv)
            db.flush()
        for field in FIELDS:
            for value in _values(getattr(rec, field)):
                exists = db.scalar(
                    select(Fact).where(
                        Fact.investor_id == inv.id,
                        Fact.field == field,
                        Fact.value == value,
                        Fact.source_id == source.id,
                    )
                )
                if exists:
                    exists.observed_at = datetime.now(UTC)
                else:
                    db.add(
                        Fact(investor_id=inv.id, source_id=source.id, field=field, value=value, confidence=confidence)
                    )
        touched.append(inv)
    db.flush()
    return touched


def resolve(facts: list[Fact]) -> dict[str, FieldValue]:
    by_field: dict[str, dict[str, list[Fact]]] = defaultdict(lambda: defaultdict(list))
    for f in facts:
        by_field[f.field][f.value].append(f)

    out: dict[str, FieldValue] = {}
    for field, candidates in by_field.items():
        if field in ("sectors", "portfolio", "partners"):
            # list fields: keep every value, ordered by support
            ranked = sorted(candidates.items(), key=lambda kv: -len({f.source_id for f in kv[1]}))
            out[field] = FieldValue(
                value=", ".join(v for v, _ in ranked),
                confidence=round(max(f.confidence for fs in candidates.values() for f in fs), 2),
                sources=sorted({f.source.url for fs in candidates.values() for f in fs}),
            )
            continue

        def score(item):
            _, fs = item
            return (len({f.source_id for f in fs}), max(f.confidence for f in fs), max(f.observed_at for f in fs))

        value, fs = max(candidates.items(), key=score)
        out[field] = FieldValue(
            value=value, confidence=round(max(f.confidence for f in fs), 2), sources=sorted({f.source.url for f in fs})
        )
    return out


def load_investor(db: Session, investor_id: int) -> Investor | None:
    return db.scalar(
        select(Investor)
        .where(Investor.id == investor_id)
        .options(selectinload(Investor.facts).selectinload(Fact.source))
    )


def to_out(inv: Investor) -> InvestorOut:
    return InvestorOut(id=inv.id, name=inv.name, slug=inv.slug, summary=inv.summary, fields=resolve(inv.facts))


def profile_text(inv: Investor) -> str:
    fields = resolve(inv.facts)
    return inv.name + "\n" + "\n".join(f"{k}: {v.value}" for k, v in sorted(fields.items()))


def refresh_embedding(db: Session, inv: Investor) -> None:
    inv.embedding = embeddings.embed([profile_text(inv)])[0]


def search(db: Session, query: str, limit: int = 10) -> list[SearchHit]:
    q = embeddings.embed([query])[0]
    if IS_POSTGRES:
        # pgvector's cosine-distance operator; q is bound through the column type (-> vector)
        dist = Investor.embedding.op("<=>", return_type=Float)(q)
        rows = db.execute(
            select(Investor.id, Investor.name, dist.label("d"))
            .where(Investor.embedding.isnot(None))
            .order_by(dist)
            .limit(limit)
        ).all()
        return [SearchHit(id=r.id, name=r.name, score=round(1 - r.d, 4)) for r in rows]
    rows = db.scalars(select(Investor).where(Investor.embedding.isnot(None))).all()
    hits = sorted(((embeddings.cosine(q, r.embedding), r) for r in rows), key=lambda t: -t[0])[:limit]
    return [SearchHit(id=r.id, name=r.name, score=round(s, 4)) for s, r in hits]
