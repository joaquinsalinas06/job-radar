import asyncio

import pytest
from fastapi import HTTPException

from apps.api.routers.settings import _knowledge_path
from services.ingestion import pipeline
from services.ingestion.base import IngestResult
from services.matching.profile import load_profile


class _Fake:
    def __init__(self, name: str, fail: bool = False):
        self.name, self.fail = name, fail


async def test_broken_source_does_not_stop_the_others(monkeypatch):
    async def run(ingester, dry_run=False):
        await asyncio.sleep(0)
        if ingester.fail:
            raise RuntimeError("boom")
        return IngestResult(source=ingester.name, success=True, count=2)

    monkeypatch.setattr(pipeline, "_build_ingesters", lambda c, s=None: [_Fake("a", True), _Fake("b")])
    monkeypatch.setattr(pipeline, "_run_ingester_isolated", run)

    result = await pipeline.run_pipeline()

    assert result.total_inserted == 2
    assert result.total_errors == 1


def test_preferences_come_from_profile_md(tmp_path):
    (tmp_path / "profile.md").write_text(
        "---\ntarget_seniority: junior\ntarget_remote: any\ntarget_salary_min: 0\n---\n"
    )
    profile = load_profile(str(tmp_path))
    assert (profile.target_seniority, profile.target_remote, profile.target_salary_min) == ("junior", "any", 0)


@pytest.mark.parametrize("bad", ["../.env", "../../x.md", "/etc/passwd", "skills/../../x.md"])
def test_knowledge_path_stays_inside(bad):
    with pytest.raises(HTTPException):
        _knowledge_path(bad)
