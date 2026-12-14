import hashlib
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from app.config import get_settings

MAX_CHARS = 40_000  # keep prompts bounded; investor pages rarely need more


@dataclass
class Page:
    url: str
    title: str
    text: str
    sha256: str


def html_to_page(url: str, html: str) -> Page:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
        tag.decompose()
    title = (soup.title.string or "").strip() if soup.title else ""
    lines = [ln.strip() for ln in soup.get_text("\n").splitlines()]
    text = "\n".join(ln for ln in lines if ln)[:MAX_CHARS]
    return Page(url=url, title=title, text=text, sha256=hashlib.sha256(text.encode()).hexdigest())


def fetch(url: str) -> Page:
    s = get_settings()
    with httpx.Client(timeout=s.http_timeout_s, follow_redirects=True, headers={"User-Agent": s.user_agent}) as c:
        r = c.get(url)
        r.raise_for_status()
        return html_to_page(str(r.url), r.text)
