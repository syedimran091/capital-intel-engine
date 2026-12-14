"""Short investor summary where every claim points back to a numbered source."""

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from app.llm import get_chat_model
from app.models import Investor
from app.services import resolve

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Write a 3-4 sentence profile of the investor for a founder deciding whether to pitch. "
            "Use only the facts given. After each claim put the source number in brackets, e.g. [2]. "
            "If facts conflict, say so.",
        ),
        ("human", "Investor: {name}\n\nFacts:\n{facts}\n\nSources:\n{sources}"),
    ]
)


def _facts_and_sources(inv: Investor) -> tuple[str, str]:
    fields = resolve(inv.facts)
    urls: list[str] = sorted({u for fv in fields.values() for u in fv.sources})
    idx = {u: i + 1 for i, u in enumerate(urls)}
    facts = "\n".join(
        f"- {k}: {v.value} " + "".join(f"[{idx[u]}]" for u in v.sources) for k, v in sorted(fields.items())
    )
    sources = "\n".join(f"[{i}] {u}" for u, i in idx.items())
    return facts, sources


def summarize(inv: Investor) -> str:
    facts, sources = _facts_and_sources(inv)
    if not facts:
        return f"No facts collected for {inv.name} yet."
    llm = get_chat_model(temperature=0.2)
    if llm is None:
        # deterministic fallback: the fact list itself, already cited
        return f"{inv.name}.\n{facts}\n\nSources:\n{sources}"
    return (PROMPT | llm | StrOutputParser()).invoke({"name": inv.name, "facts": facts, "sources": sources})
