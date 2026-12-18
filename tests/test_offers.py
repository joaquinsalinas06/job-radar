from apps.api.database import Job
from services.ingestion.bumeran import parse_bumeran
from services.offers.salary import apply_salary, computrabajo_salary, monthly_pen


def test_salaries_become_soles_per_month_and_nonsense_is_dropped():
    assert monthly_pen(2800, 3800, "PEN", "month") == 3300
    assert monthly_pen(24000, None, "USD", "year") == 7500
    assert monthly_pen(70, 80, "USD", "year") is None  # what the old regex used to store
    assert monthly_pen(3000, None, "XYZ", "month") is None
    job = Job(hash="s", source="x", url="u", title="t", company="c")
    assert apply_salary(job, 1500, 1500, "pen", "month") and (job.salary_max, job.salary_monthly) == (None, 1500)


def test_computrabajo_card_salary():
    assert computrabajo_salary("Lima | S/. 4.000,00 (Mensual) | Hace 3 días") == (4000.0, "PEN", "month")
    assert computrabajo_salary("US$ 1.200,50 (Mensual)") == (1200.5, "USD", "month")
    assert computrabajo_salary("A convenir") is None


def test_bumeran_postings_are_peruvian_jobs():
    job, = parse_bumeran([
        {"id": 7, "titulo": "Programador Júnior", "empresa": "Acme S.A.C.", "detalle": "<p>x</p>",
         "fechaPublicacion": "09-11-2026", "localizacion": "Miraflores, Lima", "modalidadTrabajo": "Híbrido"},
        {"id": None, "titulo": "sin id"},
    ])
    assert job.url == "https://www.bumeran.com.pe/empleos/programador-junior-acme-s-a-c-7.html"
    assert (job.location, job.remote_type, job.posted_at.month) == ("Miraflores, Lima, Peru", "hybrid", 11)


def test_a_salary_from_claude_must_be_written_in_the_posting():
    from services.offers.batch import apply_verdict, numbers_in

    assert {4500.0, 3800.0, 90000.0} <= numbers_in("S/ 4.500 o S/.3,800.00, también 90k")
    answer = {"id": 1, "rating": "buena", "reasons": ["x"], "benefits": ["EPS", "inventado"],
              "salary_min": 4500, "salary_max": None, "salary_currency": "PEN", "salary_period": "month"}
    job = Job(hash="v", source="x", url="u", title="t", company="c", description_clean="Sueldo S/ 4.500 al mes")
    apply_verdict(job, answer)
    assert (job.offer_rating, job.benefits, job.salary_monthly) == ("buena", ["EPS"], 4500)
    other = Job(hash="w", source="x", url="u", title="t", company="c", description_clean="Sueldo a convenir")
    apply_verdict(other, answer)
    assert other.salary_monthly is None


def test_jobs_sort_by_salary_and_copies_are_grouped(session):
    import asyncio

    from apps.api.routers.matching import list_jobs

    def add(key, pay, source="x"):
        session.add(Job(hash=f"{key}{source}", source=source, url="u", title=key, company="c",
                        dedup_key=key, salary_monthly=pay, match_score=0.5))

    add("low", 1500), add("none", None), add("high", 6000), add("high", 6000, "y")
    session.commit()
    result = asyncio.run(list_jobs(session, sort="salary"))
    assert [j["title"] for j in result["jobs"]] == ["high", "low", "none"]
    assert result["jobs"][0]["also_in"] and result["counts"]["all"] == 3


def test_linkedin_job_page_text_and_watch_urls():
    from services.ingestion.linkedin_session import parse_posting_text, watch_url

    text = ("Acme\n\nDesarrollador Junior\n\n Ate, Perú  · hace 1 mes · 100 clics\n\nPresencial\nSolicitar\n"
            "Acerca del empleo\n\nBuscamos programar APIs.\nConfigurar alerta de empleos\nruido")
    data = parse_posting_text(text)
    assert (data["company"], data["location"], data["remote_type"], data["description"]) == (
        "Acme", "Ate, Perú", "onsite", "Buscamos programar APIs.")
    assert parse_posting_text("pantalla de verificación") is None
    assert watch_url("https://www.linkedin.com/in/alguien?x=1").endswith("/in/alguien/recent-activity/all/")
    assert watch_url("https://www.linkedin.com/company/yape/").endswith("/company/yape/posts/")
    assert "keywords=buscamos%20dev" in watch_url("buscamos dev")


def test_same_board_id_is_not_stored_twice(session):
    import asyncio

    from sqlmodel import select

    from services.ingestion.base import BaseIngester, JobRaw

    class Fake(BaseIngester):
        name, base_url = "bumeran", ""
        title = "Programador"

        async def fetch(self):
            return [JobRaw(title=self.title, company="Acme", url=f"u/{self.title}", source="bumeran",
                           description="d", source_id="77", location="Lima")]

    source = Fake()
    assert asyncio.run(source.ingest(session)).count == 1
    source.title = "Programador (urgente)"  # the company edited the posting
    result = asyncio.run(source.ingest(session))
    assert (result.count, result.skipped, len(session.exec(select(Job)).all())) == (0, 1, 1)


def test_a_search_from_chat_only_changes_what_is_searched():
    from services.ingestion.pipeline import _build_ingesters, _load_config, with_terms

    config = with_terms(_load_config(), ["practicante datos"])
    assert config["search"]["terms"] == ["practicante datos"] and config["search"]["location"] == "Peru"
    assert config["linkedin"]["posts"] == ['"estamos buscando" practicante datos']
    assert [i.name for i in _build_ingesters(config, ["getonbrd", "bumeran"])] == ["getonbrd", "bumeran"]


def test_hourly_pay_is_shown_but_not_turned_into_a_monthly_salary():
    from types import SimpleNamespace

    job = SimpleNamespace()
    assert apply_salary(job, 80, 110, "PEN", "hour")
    assert (job.salary_min, job.salary_max, job.salary_period, job.salary_monthly) == (80, 110, "hour", None)


def test_a_verification_waits_for_the_user_and_is_announced(monkeypatch):
    import asyncio

    from services.browser import session as browser

    shown = []

    async def window(context, page, state):
        shown.append(state)

    async def notify(message):
        shown.append(message)

    monkeypatch.setattr(browser, "_window", window)
    monkeypatch.setattr(browser, "_notify", notify)

    class Page:
        checks = 0

        async def bring_to_front(self):
            pass

        async def wait_for_timeout(self, ms):
            assert browser.needs_you.message == "verifica"

        async def solved_on_third_look(self, _page):
            self.checks += 1
            return self.checks < 3

    page = Page()
    assert asyncio.run(browser.wait_for_human(None, page, page.solved_on_third_look, "verifica"))
    assert shown == ["verifica", "normal", "minimized"] and browser.needs_you.message is None

    async def never(_page):
        return True

    assert not asyncio.run(browser.wait_for_human(None, page, never, "verifica", timeout=0.05))


def test_marking_a_manual_application_as_sent(session):
    import asyncio

    from apps.api.database import Application, Job
    from apps.api.routers.batch import mark_sent

    job = Job(title="Dev", company="Acme", url="u", source="bumeran", hash="h-manual")
    session.add(job)
    session.commit()
    application = Application(job_id=job.id, mode="review", status="needs_review")
    session.add(application)
    session.commit()
    asyncio.run(mark_sent(application.id, session))
    assert (application.status, job.status) == ("sent", "applied")


def test_every_search_term_gets_a_share_of_the_cap():
    from services.ingestion.linkedin_session import _take_turns

    assert _take_turns([["a1", "a2", "a3"], ["b1"], [], ["d1", "d2"]])[:4] == ["a1", "b1", "d1", "a2"]


def test_each_employer_keeps_its_own_bullets_on_the_cv():
    from apps.api.database import Job
    from services.cv.parser import CVBullet
    from services.cv.selector import select_bullets

    bullets = [CVBullet(section="experience", content=f"{firm}{i}", source=firm, original_index=n * 10 + i)
               for n, firm in enumerate(["a", "b"]) for i in range(6)]
    bullets += [CVBullet(section="projects", content=f"p{i}", source=f"p{i}", original_index=100 + i) for i in range(6)]
    picked = select_bullets(Job(title="Dev", company="x", url="u", source="s", hash="h"), bullets, None, 4)
    assert [b.source for b in picked["experience"]] == ["a"] * 4 + ["b"] * 4
    assert len(picked["projects"]) == 3


def test_keyword_ownership_and_compiling_my_own_latex(tmp_path):
    import asyncio

    import pytest

    from apps.api.routers.cv import knows
    from services.cv.renderer import CVCompilationError, compile_latex

    text = "uso javascript y c++ a diario"
    assert knows("JavaScript", set(), text) and knows("C++", set(), text) and not knows("Java", set(), text)
    ok = "\\documentclass{article}\\begin{document}Hola, este es mi CV escrito a mano.\\end{document}"
    assert asyncio.run(compile_latex(1, ok, str(tmp_path))).endswith(".pdf")
    with pytest.raises(CVCompilationError, match="Undefined control sequence"):
        asyncio.run(compile_latex(1, ok.replace("Hola", "\\noexiste"), str(tmp_path)))


def test_the_cv_only_lists_skills_that_are_mine_and_chosen():
    from apps.api.database import Job
    from services.cv.renderer import _build_context
    from services.cv.tailor import available_skills, only_mine

    mine = available_skills("tests/fixtures/knowledge")
    assert only_mine(["Inventado", mine[0].upper()], mine[:1]) == mine[:1]
    assert only_mine(["Inventado"], mine) is None
    job = Job(title="Dev", company="x", url="u", source="s", hash="h")
    context = _build_context(job, {}, "tests/fixtures/knowledge", skills=[mine[-1]])
    assert [item for g in context["skill_groups"] for item in g["items"]] == [mine[-1]]


def test_no_employer_is_left_empty_and_chosen_skills_reach_the_pdf():
    import inspect

    from services.cv import tailor
    from services.cv.parser import CVBullet

    bullets = [CVBullet(section="experience", content=f"{firm}{i}", source=firm, original_index=n * 10 + i)
               for n, firm in enumerate(["valinor", "otra"]) for i in range(4)]
    selected = {"experience": bullets[4:8]}  # everything went to one employer
    tailor.keep_every_employer(selected, bullets)
    assert [b.source for b in selected["experience"]].count("valinor") == 2
    assert "spellings=spellings, skills=skills)" in inspect.getsource(tailor.build_cv)


def test_scoring_survives_without_a_profile_embedding():
    import asyncio

    from apps.api.database import Job
    from services.matching.semantic import semantic_score

    job = Job(id=1, title="Dev", company="x", url="u", source="s", hash="h")
    assert asyncio.run(semantic_score(job, [], conn=None)) == 0.0
