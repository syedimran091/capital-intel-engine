from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

FIELDS = ("hq", "stage_focus", "sectors", "check_size", "portfolio", "partners", "website")


class ExtractedInvestor(BaseModel):
    """What the LLM must return for one page. Unknown fields stay null instead of
    being guessed: a wrong cheque size is worse than a missing one."""

    name: str = Field(description="Fund or angel name exactly as written on the page")
    hq: str | None = Field(None, description="City, country")
    stage_focus: str | None = Field(None, description="e.g. Pre-seed, Seed, Series A")
    sectors: list[str] = Field(default_factory=list)
    check_size: str | None = Field(None, description="Typical cheque, with currency, as written")
    portfolio: list[str] = Field(default_factory=list)
    partners: list[str] = Field(default_factory=list)
    website: str | None = None


class ExtractedPage(BaseModel):
    investors: list[ExtractedInvestor] = Field(default_factory=list)


class SourceIn(BaseModel):
    urls: list[HttpUrl] = Field(min_length=1, max_length=100)


class SourceOut(BaseModel):
    id: int
    url: str
    status: str
    error: str | None = None
    fetched_at: datetime | None = None


class FieldValue(BaseModel):
    value: str
    confidence: float
    sources: list[str]


class InvestorOut(BaseModel):
    id: int
    name: str
    slug: str
    summary: str | None
    fields: dict[str, FieldValue]


class SearchHit(BaseModel):
    id: int
    name: str
    score: float
