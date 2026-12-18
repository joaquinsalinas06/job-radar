import pytest

from services.ingestion.remoteok import RemoteOKIngester
from services.ingestion.remotive import RemotiveIngester
from services.ingestion.greenhouse import GreenhouseIngester
from services.ingestion.lever import LeverIngester
from services.ingestion.base import JobRaw


# ── RemoteOK ───────────────────────────────────────────────────────────────

async def test_remoteok_fetch_filters_by_tag(httpx_mock):
    httpx_mock.add_response(
        url="https://remoteok.com/api",
        json=[
            {"legal": "disclaimer"},  # first item always skipped
            {
                "id": "1",
                "position": "Python Backend Engineer",
                "company": "Acme",
                "url": "https://remoteok.io/jobs/1",
                "description": "We need Python developers",
                "tags": ["python", "fastapi"],
                "date": "2024-01-15T00:00:00Z",
            },
            {
                "id": "2",
                "position": "iOS Developer",
                "company": "Mobile Co",
                "url": "https://remoteok.io/jobs/2",
                "description": "Swift developer",
                "tags": ["swift", "ios"],
                "date": "2024-01-15T00:00:00Z",
            },
        ],
    )
    ingester = RemoteOKIngester(tags=["python", "fastapi"])
    results = await ingester.fetch()
    assert len(results) == 1
    assert results[0].title == "Python Backend Engineer"
    assert results[0].source == "remoteok"
    assert results[0].source_id == "1"


async def test_remoteok_jobraw_fields(httpx_mock):
    httpx_mock.add_response(
        url="https://remoteok.com/api",
        json=[
            {"legal": "info"},
            {
                "id": "99",
                "position": "Senior Python Dev",
                "company": "TechCo",
                "url": "https://remoteok.io/jobs/99",
                "description": "<p>Python FastAPI role</p>",
                "tags": ["python"],
                "date": "2024-06-01T00:00:00Z",
            },
        ],
    )
    ingester = RemoteOKIngester(tags=["python"])
    results = await ingester.fetch()
    job = results[0]
    assert isinstance(job, JobRaw)
    assert job.company == "TechCo"
    assert job.posted_at is not None


# ── Remotive ───────────────────────────────────────────────────────────────

async def test_remotive_fetch_single_page(httpx_mock):
    # 1 result < PAGE_SIZE(100) → ingester stops without fetching next page
    httpx_mock.add_response(
        url="https://remotive.com/api/remote-jobs?category=software-dev&limit=100&offset=0",
        json={
            "jobs": [
                {
                    "id": 101,
                    "title": "Full Stack Developer",
                    "company_name": "Remote Corp",
                    "url": "https://remotive.com/job/101",
                    "description": "React and Node.js role",
                    "publication_date": "2024-01-20T00:00:00",
                },
            ]
        },
    )
    ingester = RemotiveIngester(category="software-dev")
    results = await ingester.fetch()
    assert len(results) == 1
    assert results[0].title == "Full Stack Developer"
    assert results[0].source == "remotive"


# ── Greenhouse ─────────────────────────────────────────────────────────────

async def test_greenhouse_fetch_known_company(httpx_mock):
    httpx_mock.add_response(
        url="https://boards-api.greenhouse.io/v1/boards/stripe/jobs?content=true",
        json={
            "jobs": [
                {
                    "id": 201,
                    "title": "Backend Engineer",
                    "absolute_url": "https://boards.greenhouse.io/stripe/jobs/201",
                    "content": "We use Python and Go.",
                },
            ]
        },
    )
    ingester = GreenhouseIngester(companies=["stripe"])
    results = await ingester.fetch()
    assert len(results) == 1
    assert results[0].title == "Backend Engineer"
    assert results[0].source == "greenhouse"


async def test_greenhouse_skips_404(httpx_mock):
    httpx_mock.add_response(
        url="https://boards-api.greenhouse.io/v1/boards/unknownco/jobs?content=true",
        status_code=404,
    )
    ingester = GreenhouseIngester(companies=["unknownco"])
    results = await ingester.fetch()
    assert results == []


# ── Lever ──────────────────────────────────────────────────────────────────

async def test_lever_fetch_known_company(httpx_mock):
    httpx_mock.add_response(
        url="https://api.lever.co/v0/postings/netflix?mode=json",
        json=[
            {
                "id": "abc-123",
                "text": "Senior Software Engineer",
                "hostedUrl": "https://jobs.lever.co/netflix/abc-123",
                "descriptionPlain": "Python and Spark experience required.",
            }
        ],
    )
    ingester = LeverIngester(companies=["netflix"])
    results = await ingester.fetch()
    assert len(results) == 1
    assert results[0].title == "Senior Software Engineer"
    assert results[0].source == "lever"
    assert results[0].source_id == "abc-123"


async def test_lever_skips_404(httpx_mock):
    httpx_mock.add_response(
        url="https://api.lever.co/v0/postings/unknownco?mode=json",
        status_code=404,
    )
    ingester = LeverIngester(companies=["unknownco"])
    results = await ingester.fetch()
    assert results == []


async def test_greenhouse_keeps_content_without_metadata(httpx_mock):
    from services.ingestion.greenhouse import GreenhouseIngester

    httpx_mock.add_response(json={"jobs": [
        {"id": 1, "title": "Dev", "absolute_url": "https://x/1", "content": "&lt;p&gt;Python&lt;/p&gt;", "metadata": None}
    ]})
    results = await GreenhouseIngester(companies=["acme"]).fetch()
    assert results[0].description == "<p>Python</p>"
