from apps.api.config import Settings


def test_settings_defaults():
    s = Settings()
    assert s.ollama_host == "http://localhost:11434"
    assert s.ollama_embed_model == "nomic-embed-text"
    assert s.ollama_chat_model == "llama3.1:8b"
    assert s.api_port == 8000
    assert s.database_url == "sqlite:///./data/jobs.db"
    assert s.latex_compiler == "pdflatex"
    assert s.cv_output_dir == "./data/generated_cvs"
    assert s.ingestion_cron == "0 8 * * *"


def test_settings_env_override(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://remote:11434")
    monkeypatch.setenv("API_PORT", "9000")
    s = Settings()
    assert s.ollama_host == "http://remote:11434"
    assert s.api_port == 9000
