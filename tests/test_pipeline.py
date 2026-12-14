from app.ingest.extract import extract
from app.ingest.fetch import html_to_page
from app.pipeline import process_source
from app.services import get_or_create_source, load_investor, search, to_out
from tests.fixtures import PAGE_A, PAGE_B, PAGE_OTHER


def test_html_cleanup_drops_scripts_and_nav():
    page = html_to_page("https://a.test", PAGE_A)
    assert "track()" not in page.text
    assert "Home About" not in page.text
    assert page.title.startswith("Monsoon Ventures")


def test_rule_based_extraction():
    out = extract(html_to_page("https://a.test", PAGE_A))
    assert len(out.investors) == 1
    inv = out.investors[0]
    assert inv.name == "Monsoon Ventures"
    assert inv.sectors == ["AI", "Fintech", "Climate"]
    assert inv.check_size == "₹50L - ₹2Cr"


def _ingest(db, url, html):
    src = get_or_create_source(db, url)
    db.commit()
    return process_source(db, src.id, html=html)


def test_two_sources_merge_with_provenance(db):
    [inv_id] = _ingest(db, "https://a.test/monsoon", PAGE_A)
    [same_id] = _ingest(db, "https://b.test/monsoon", PAGE_B)
    assert inv_id == same_id, "same fund from two sites must merge into one investor"

    out = to_out(load_investor(db, inv_id))
    hq = out.fields["hq"]
    assert hq.value == "Hyderabad, India"
    assert hq.sources == ["https://a.test/monsoon", "https://b.test/monsoon"]

    # conflicting cheque sizes: one source each, so both are kept as candidates and one wins
    assert out.fields["check_size"].value in {"₹50L - ₹2Cr", "₹1Cr - ₹3Cr"}
    assert len(out.fields["check_size"].sources) == 1

    # list field: AI is backed by two sources so it ranks first
    assert out.fields["sectors"].value.startswith("AI")
    assert "SaaS" in out.fields["sectors"].value
    assert out.summary and "[1]" in out.summary


def test_reprocessing_unchanged_page_is_a_noop(db):
    _ingest(db, "https://a.test/monsoon", PAGE_A)
    assert _ingest(db, "https://a.test/monsoon", PAGE_A) == []


def test_semantic_search_ranks_relevant_fund_first(db):
    _ingest(db, "https://a.test/monsoon", PAGE_A)
    _ingest(db, "https://c.test/deccan", PAGE_OTHER)
    hits = search(db, "climate fintech seed fund in Hyderabad")
    assert hits[0].name == "Monsoon Ventures"


def test_failed_fetch_is_recorded(db):
    src = get_or_create_source(db, "http://127.0.0.1:9/unreachable")
    db.commit()
    try:
        process_source(db, src.id)
    except Exception:
        pass
    db.refresh(src)
    assert src.status == "failed" and src.error
