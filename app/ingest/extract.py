"""Page text -> structured investor records.

With a real LLM we use LangChain's structured output so the model has to return
a valid ExtractedPage. Without one (tests, offline) a small rule-based parser
handles pages written as "Label: value" lines.
"""

import re

from langchain_core.prompts import ChatPromptTemplate

from app.ingest.fetch import Page
from app.llm import get_chat_model
from app.schemas import ExtractedInvestor, ExtractedPage

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You extract venture investors from web pages. Only use facts written on the page. "
            "If a field is not stated, leave it null. Never guess cheque sizes or locations.",
        ),
        ("human", "URL: {url}\nTITLE: {title}\n\n{text}"),
    ]
)

_LABELS = {
    "hq": r"(?:hq|headquarters|based in|location)",
    "stage_focus": r"(?:stage|stages|stage focus)",
    "sectors": r"(?:sectors?|focus areas?|industries)",
    "check_size": r"(?:cheque size|check size|ticket size|investment size)",
    "portfolio": r"(?:portfolio|investments)",
    "partners": r"(?:partners?|team)",
    "website": r"(?:website|web)",
}
_LIST_FIELDS = {"sectors", "portfolio", "partners"}


def _rule_based(page: Page) -> ExtractedPage:
    found: dict[str, object] = {}
    name = None
    for line in page.text.splitlines():
        m = re.match(r"^\s*(?:fund|investor|name)\s*[:\-]\s*(.+)$", line, re.I)
        if m:
            name = m.group(1).strip()
            continue
        for field, pat in _LABELS.items():
            m = re.match(rf"^\s*{pat}\s*[:\-]\s*(.+)$", line, re.I)
            if m:
                val = m.group(1).strip()
                found[field] = (
                    [v.strip() for v in re.split(r"[,;|]", val) if v.strip()] if field in _LIST_FIELDS else val
                )
    name = name or page.title.split("|")[0].strip()
    if not name or not found:
        return ExtractedPage()
    return ExtractedPage(investors=[ExtractedInvestor(name=name, **found)])


def extract(page: Page) -> ExtractedPage:
    llm = get_chat_model()
    if llm is None:
        return _rule_based(page)
    chain = PROMPT | llm.with_structured_output(ExtractedPage)
    return chain.invoke({"url": page.url, "title": page.title, "text": page.text})
