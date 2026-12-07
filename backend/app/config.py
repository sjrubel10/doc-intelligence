from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SQLite by default so it runs out of the box; set to
    # postgresql+psycopg://user:pass@localhost:5432/docintel for PostgreSQL.
    database_url: str = "sqlite:///./data/app.db"
    data_dir: Path = Path("./data")
    max_upload_mb: int = 200
    anthropic_api_key: str | None = None
    claude_model: str = "claude-opus-5-5"
    app_api_key: str | None = None  # if set, scripts can call /api with header X-API-Key
    admin_username: str = "admin"
    admin_password: str | None = None  # if set: admin login is required (account created on first start)
    secret_key: str | None = None  # signs login tokens; default: a random key kept in the data folder
    inline_jobs: bool = False  # run jobs synchronously (tests)
    workers: int = 2
    llm_parallel: int = 4  # concurrent AI calls when one file holds many invoices
    cors_origins: str = "http://localhost:3000"
    max_llm_chars: int = 400_000
    amount_tolerance: float = 0.02


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
(settings.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
