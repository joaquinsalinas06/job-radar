from services.ingestion.base import JobRaw
from services.normalization.normalizer import _clean_html, _normalize_company, normalize


def test_clean_html_strips_tags():
    html = "<p>Hello <strong>world</strong></p>"
    assert _clean_html(html) == "Hello world"


def test_clean_html_collapses_whitespace():
    html = "<p>too   many    spaces</p>"
    result = _clean_html(html)
    assert "  " not in result


def test_clean_html_plain_text_passthrough():
    text = "No HTML here"
    assert _clean_html(text) == text


def test_clean_html_nested():
    html = "<div><ul><li>Item 1</li><li>Item 2</li></ul></div>"
    result = _clean_html(html)
    assert "Item 1" in result
    assert "Item 2" in result
    assert "<" not in result


def test_normalize_company_title_case():
    assert _normalize_company("acme corp") == "Acme Corp"
    assert _normalize_company("  STRIPE  ") == "Stripe"


def test_normalize_sets_required_fields():
    raw = JobRaw(
        title="  Backend Engineer  ",
        company="acme corp",
        url="https://example.com/job/42",
        description="<p>Python developer needed</p>",
        source="test",
        source_id="42",
    )
    job = normalize(raw)
    assert job.title == "Backend Engineer"
    assert job.company == "Acme Corp"
    assert job.source == "test"
    assert job.source_id == "42"
    assert job.status == "new"


def test_normalize_cleans_description():
    raw = JobRaw(
        title="Dev",
        company="Co",
        url="https://example.com/1",
        description="<b>Senior</b> Python <em>developer</em>",
        source="test",
    )
    job = normalize(raw)
    assert "<b>" not in (job.description_clean or "")
    assert "Senior" in (job.description_clean or "")
    assert "Python" in (job.description_clean or "")


def test_normalize_hash_computed():
    raw = JobRaw(title="Dev", company="Co", url="https://example.com/1", description="desc", source="test")
    job = normalize(raw)
    assert len(job.hash) == 64


def test_normalize_fallback_source_id():
    raw = JobRaw(title="Dev", company="Co", url="https://example.com/job/99", description="d", source="test")
    job = normalize(raw)
    assert job.source_id is not None
    assert len(job.source_id) > 0
