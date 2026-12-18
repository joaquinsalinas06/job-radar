import asyncio
import shutil

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from services.cv.renderer import CVCompilationError, compile_latex


@pytest.mark.parametrize("headers", [
    {"origin": "https://evil.example"},
    {"sec-fetch-site": "cross-site"},
    {"host": "evil.example"},
])
def test_foreign_requests_are_rejected(headers: dict) -> None:
    assert TestClient(app).get("/api/pipeline/run-stream", headers=headers).status_code in (400, 403)


@pytest.mark.skipif(not (shutil.which("pdflatex") and shutil.which("sandbox-exec")), reason="needs pdflatex on macOS")
def test_latex_cannot_read_outside_its_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)  # sandbox hides "home"
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET")
    source = "\\documentclass{article}\\begin{document}\\input{%s}\\end{document}" % secret
    with pytest.raises(CVCompilationError):
        asyncio.run(compile_latex(1, source, str(tmp_path / "out")))
