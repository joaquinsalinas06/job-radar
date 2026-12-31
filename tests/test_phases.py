import pytest
import pytest
from sqlmodel import Session

from apps.api.database import Application, Job
from apps.api.routers.batch import JobFilter, matching_jobs
from services import memory
from services.apply.forms import FormPlan, answer_for, blocking_reasons
from services.apply.runner import already_sent
from services.cv.spelling import apply_spellings, job_spellings
from services.cv.tailor import validate_rewrite
from services.extraction.regex_extractors import extract_tech
from services.matching.engine import discard_reason
from services.normalization.skills import canonical
from services.ranking_config import RankingConfig, load_ranking

_ME = {"name": "Ada Lovelace", "email": "ada@real.dev", "phone": "999", "linkedin": "ada"}


def test_react_spellings_are_one_skill():
    assert canonical("React.js") == canonical("ReactJS") == canonical("react")
    assert set(extract_tech("We need ReactJS and Node.js")) == {"react", "node.js"}
    assert "javascript" not in extract_tech("Node.js only")


def test_job_wording_is_used_once_and_never_added():
    pending = job_spellings("Experience with React.js required", ["react", "docker"])
    assert apply_spellings("React", pending) == "React.js"
    assert apply_spellings("React", pending) == "React"
    assert apply_spellings("Python", job_spellings("React.js", ["react"])) == "Python"


@pytest.mark.parametrize("rewrite", [
    "Built REST APIs in Python serving 2000 users",
    "Built REST APIs in Python and Kubernetes",
    "Directed the company strategy",
])
def test_rewrite_cannot_invent(rewrite):
    assert validate_rewrite("Built REST APIs in Python", rewrite)


def test_faithful_rewrite_is_accepted():
    assert validate_rewrite("Built REST APIs in Python", "Built Python REST APIs") == []


def test_weights_must_sum_to_one():
    data = load_ranking().model_dump()
    data["weights"]["semantic"] = 0.9
    with pytest.raises(ValueError):
        RankingConfig(**data)


def test_memory_overrides_apply_and_are_bounded(tmp_path, monkeypatch):
    (tmp_path / "memoria.md").write_text("- nada de soporte\n```yaml\nrelevance_threshold: 0.6\n```\n")
    assert load_ranking(str(tmp_path)).relevance_threshold == 0.6
    bounded = memory._bounded_overrides({"weights": {"semantic": 5.0}, "relevance_threshold": 5}, {})
    assert bounded["relevance_threshold"] == 0.8
    assert bounded["weights"]["semantic"] <= load_ranking().weights["semantic"] + 0.1 + 1e-6


def test_irrelevant_job_is_discarded_with_reason():
    cfg = load_ranking()
    job = Job(hash="a", source="t", url="u", title="Cajero", company="X", relevance_prob=0.05, category="non_tech")
    assert "non_tech" in discard_reason(job, cfg)
    job.relevance_prob = None  # Kev offline: never discard blindly
    assert discard_reason(job, cfg) is None


def test_unknown_question_blocks_sending():
    plan = FormPlan(unknown=["Do you require visa sponsorship?"], resume_attached=True)
    assert blocking_reasons(plan, _ME)
    assert blocking_reasons(FormPlan(resume_attached=True), _ME) == []


def test_placeholder_profile_and_captcha_block_sending():
    assert blocking_reasons(FormPlan(resume_attached=True), {"name": "Your Name", "email": "you@example.com"})
    assert blocking_reasons(FormPlan(resume_attached=True, captcha=True), _ME)


def test_answers_come_only_from_profile():
    assert answer_for("First Name *", _ME) == "Ada"
    assert answer_for("Email*", _ME) == "ada@real.dev"
    assert answer_for("What are your salary expectations?", _ME) is None
    assert answer_for("What are your salary expectations?", {**_ME, "application_answers": {"salary": "S/ 3000"}}) == "S/ 3000"
    assert answer_for("Are you legally authorized to work in the location of this position, without a visa?", {**_ME, "location": "Lima"}) is None


def test_batch_filter_skips_sent_and_discarded(session: Session):
    for i, extra in enumerate([{}, {"discard_reason": "no"}, {}], start=1):
        session.add(Job(id=i, hash=str(i), source="t", url=f"u{i}", title="Dev", company="C",
                        remote_type="remote", match_score=0.8, **extra))
    session.add(Application(job_id=3, status="sent"))
    session.commit()
    assert [j.id for j in matching_jobs(session, JobFilter(remote_type="remote"))] == [1]
    assert already_sent(session, 3) and not already_sent(session, 1)


async def test_dry_run_never_sends(monkeypatch):
    from services.apply import runner

    seen = {}

    async def fake_fill(page, job, pdf_path, send, may_send=None):
        seen["send"] = send
        raise RuntimeError("stop here")

    class Page:
        async def close(self):
            pass

    class Context:
        async def new_page(self):
            return Page()

    class Session:
        def get(self, *_):
            return type("CV", (), {"pdf_path": "x.pdf"})()

        def add(self, *_):
            pass

        def commit(self):
            pass

    monkeypatch.setenv("APPLY_DRY_RUN", "true")
    runner.get_settings.cache_clear()
    monkeypatch.setattr(runner, "fill_form", fake_fill)
    application = type("A", (), {"cv_generation_id": 1, "status": "", "error": None, "answers": None, "job_id": 1})()
    try:
        await runner._submit(Session(), application, type("J", (), {"id": 1})(), Context(), send=True)
    except RuntimeError:
        pass
    finally:
        runner.get_settings.cache_clear()
    assert seen["send"] is False


def test_linkedin_posting_text_is_extracted():
    from services.ingestion.jobspy_source import parse_linkedin_posting

    html = '<div class="show-more-less-html__markup"><p>Buscamos <b>backend</b></p></div>'
    assert "backend" in parse_linkedin_posting(html)
    assert parse_linkedin_posting("<html></html>") == ""


def test_subscription_guard_blocks_api_keys(tmp_path, monkeypatch):
    from services.llm import claude

    monkeypatch.setattr(claude, "status_path", lambda: tmp_path / "status.json")
    claude.check_subscription({"apiKeySource": "none"})
    with pytest.raises(claude.ClaudeError):
        claude.check_subscription({"apiKeySource": "ANTHROPIC_API_KEY"})


def test_requirement_match_and_quality_score():
    from services.insights import requirement_match
    from services.quality import score

    result = requirement_match(["Python avanzado", "Kubernetes", "Buena comunicación"], {"python"})
    assert [r["have"] for r in result] == [True, False, None]
    assert score([{"ok": True, "weight": 3}, {"ok": False, "weight": 1}]) == 75


def test_your_cv_picks_are_respected():
    from services.cv.parser import CVBullet
    from services.cv.tailor import selection_from_picks

    bullets = [CVBullet("experience", "uno", original_index=0), CVBullet("experience", "dos", original_index=1),
               CVBullet("education", "curso", original_index=0)]
    chosen = selection_from_picks(bullets, [{"id": 1, "text": "dos editado"}, {"id": 99, "text": "x"}, {"id": 0, "text": ""}])
    assert [b.content for b in chosen["experience"]] == ["dos editado", "uno"]
    assert [b.content for b in chosen["education"]] == ["curso"]


def test_location_fit_follows_the_work_mode():
    from apps.api.database import Job
    from services.matching.location import location_fit
    from services.ranking_config import load_ranking

    cfg = load_ranking()

    def fit(location, mode, source="lever"):
        job = Job(title="t", company="c", url="u", source=source, hash="h", location=location, remote_type=mode)
        return location_fit(job, cfg)[0]

    assert fit("New York, NY", "remote") == "ok"
    assert fit("London", "hybrid") == "doubt"
    assert fit("London", None) == "doubt"
    assert fit("Washington, D.C.", "onsite") == "no"
    assert fit("USA Only", "remote") == "doubt"
    assert fit("Remote, AMER", "remote") == "ok"
    assert fit("San Isidro, LIM, Peru", "onsite") == "ok"
    assert fit("North America", "onsite") == "no"
    assert fit("Trujillo", "onsite", source="computrabajo") == "ok"


def test_tech_used_in_projects_counts_as_a_skill(tmp_path):
    from services.matching.profile import load_profile

    (tmp_path / "projects").mkdir()
    (tmp_path / "projects" / "a.md").write_text("- Panel hecho con TypeScript y React\n")
    assert {"typescript", "react"} <= load_profile(str(tmp_path)).skills


def test_cv_template_omits_projects_without_bullets():
    from pathlib import Path

    from services.cv.renderer import _build_context, _make_jinja_env

    job = type("J", (), {"title": "Dev", "company": "Acme"})()
    context = _build_context(job, {}, "tests/fixtures/knowledge")
    tex = _make_jinja_env(Path("templates/latex")).get_template("main.j2").render(**context)
    assert context["projects"] == [] and "section{Projects}" not in tex and "section{Experience}" in tex


def test_home_jobs_outrank_foreign_remote_and_thin_evidence_is_tempered():
    from apps.api.database import Job
    from services.matching.location import location_score
    from services.matching.scorer import _tempered
    from services.ranking_config import load_ranking

    cfg = load_ranking()

    def at(location: str, remote: str) -> float:
        return location_score(Job(source="x", location=location, remote_type=remote, title="t", company="c"), cfg)[0]

    assert at("Lima, Perú", "onsite") > at("LATAM", "remote") > at("Remote", "remote") > at("Berlin", "hybrid")
    assert _tempered(1.0, 2, cfg) < _tempered(1.0, 10, cfg) < 1.0


def test_spanish_entry_level_titles():
    from services.extraction.regex_extractors import extract_entry_level

    assert extract_entry_level("Programa Start Dev 2027 – Trainee en Desarrollo") == "intern"
    assert extract_entry_level("Practicante de Inteligencia de Negocios") == "intern"
    assert extract_entry_level("Senior Backend Engineer") is None


def test_untagged_jobs_are_sql_null_so_auto_tagging_finds_them(session):
    from sqlmodel import col, select

    from apps.api.database import Job

    session.add(Job(hash="n1", source="x", url="u", title="t", company="c", insights=None))
    session.commit()
    assert session.exec(select(Job).where(col(Job.insights).is_(None))).first() is not None


def test_batch_filter_can_keep_only_home_jobs(session):
    from apps.api.database import Job
    from apps.api.routers.batch import JobFilter, matching_jobs

    for i, place in enumerate(["Lima, Peru", "Berlin, Germany"]):
        session.add(Job(hash=f"h{i}", source="x", url=f"u{i}", title="Dev", company="c", location=place, match_score=0.5))
    session.commit()
    assert [j.location for j in matching_jobs(session, JobFilter(home_only=True))] == ["Lima, Peru"]


def test_applying_prefers_the_cv_you_edited(session, tmp_path):
    from apps.api.database import CVGeneration, Job
    from services.apply.runner import edited_cv

    job = Job(hash="e1", source="x", url="u", title="t", company="c")
    session.add(job)
    session.commit()
    pdf = tmp_path / "cv.pdf"
    pdf.write_bytes(b"%PDF")
    session.add(CVGeneration(job_id=job.id, pdf_path=str(pdf), custom=True))
    session.add(CVGeneration(job_id=job.id, pdf_path=str(pdf)))  # a later automatic one
    session.commit()
    assert edited_cv(session, job.id).custom is True
    assert edited_cv(session, job.id + 1) is None


def test_claude_tags_new_jobs_before_better_backlog(session, monkeypatch):
    import asyncio
    from datetime import datetime, timedelta, timezone

    from apps.api.database import Job
    from services import insights

    async def fake_brief(job):
        return {"tags": [job.title]}

    monkeypatch.setattr(insights, "claude_available", lambda: True)
    monkeypatch.setattr(insights, "brief_job", fake_brief)
    since = datetime.now(timezone.utc)
    old = Job(hash="t-old", source="x", url="u", title="old", company="c", description_clean="d",
              match_score=0.9, ingested_at=since - timedelta(days=1))
    new = Job(hash="t-new", source="x", url="u", title="new", company="c", description_clean="d", match_score=0.2)
    session.add_all([old, new])
    session.commit()
    assert asyncio.run(insights.tag_top_jobs(session, 1, since=since)) == 1
    session.refresh(old)
    session.refresh(new)
    assert new.insights == {"tags": ["new"]} and old.insights is None
