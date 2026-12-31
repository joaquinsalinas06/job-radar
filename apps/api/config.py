from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # AI Provider
    ai_provider: str = "claude"
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    groq_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3-8b-instruct:free"
    groq_model: str = "llama3-8b-8192"

    # Ollama (local fallback only)
    ollama_host: str = "http://localhost:11434"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_chat_model: str = "llama3.1:8b"

    # Kev (local decision model, https://github.com/jaredpalmer/kev)
    kev_url: str = "http://127.0.0.1:8009"

    # Optional sources
    jooble_api_key: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""

    # FastAPI
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    claude_batch_config_dir: str = ""  # e.g. ~/.claude-z; empty = same account as the rest
    data_dir: str = "./data"
    apply_dry_run: bool = False  # true: fill forms and screenshot, never click submit

    # Approval before each send: "file" is the test channel (data/approvals/outbox|inbox.jsonl).
    # A WhatsApp channel (Hayloft) plugs in here once it has a real way in and out.
    approval_channel: str = "file"
    approval_owner: str = "me"  # the only sender whose replies count
    approval_ttl_hours: int = 12

    # "Postular con Claude": an agent fills each form with your mini yo, then waits for your yes
    mini_yo_dir: str = "./data/mini-yo"
    agent_model: str = "sonnet"  # filling forms does not need a bigger model
    agent_headless: bool = False  # false: you can watch the browser while it fills
    agent_max_turns: int = 80
    agent_concurrency: int = 2  # forms filled at the same time
    apply_daily_limit: int = 20  # submissions per day, whoever approved them
    linkedin_daily_limit: int = 5  # LinkedIn restricts accounts that apply too fast: low on purpose
    linkedin_step_seconds: float = 3.0  # pause before each browser step on LinkedIn (plus up to 2 s)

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
    target_salary_min: int = 0  # soles per month
    knowledge_dir: str = "./knowledge"


@lru_cache
def get_settings() -> Settings:
    return Settings()
