from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # AI Provider
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    groq_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3-8b-instruct:free"
    groq_model: str = "llama3-8b-8192"

    # Ollama (local fallback only)
    ollama_host: str = "http://localhost:11434"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_chat_model: str = "llama3.1:8b"

    # FastAPI
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Database
    database_url: str = "sqlite:///./data/jobs.db"

    # PDF generation
    latex_compiler: str = "pdflatex"
    cv_output_dir: str = "./data/generated_cvs"

    # Scheduler
    scheduler_enabled: bool = False
    ingestion_cron: str = "0 8 * * *"
    embedding_cron: str = "30 8 * * *"

    # Logging
    log_level: str = "INFO"

    # User profile preferences
    target_seniority: str = "mid"
    target_remote: str = "remote"
    target_salary_min: int = 80_000
    knowledge_dir: str = "./knowledge"


@lru_cache
def get_settings() -> Settings:
    return Settings()
