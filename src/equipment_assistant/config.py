"""Environment-backed settings for the application and its services."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = (
        "postgresql+psycopg://equipment_mcp:equipment_mcp@localhost:5432/equipment_booking"
    )
    app_database_url: str = (
        "postgresql+psycopg://equipment_app:equipment_app@localhost:5432/equipment_booking"
    )
    checkpoint_database_url: str = (
        "postgresql://equipment_app:equipment_app@localhost:5432/equipment_booking"
    )
    migration_database_url: str = (
        "postgresql+psycopg://equipment_admin:equipment_admin@localhost:5432/equipment_booking"
    )
    mcp_db_user: str = "equipment_mcp"
    mcp_db_password: str = ""
    app_db_user: str = "equipment_app"
    app_db_password: str = ""
    mcp_server_url: str = "http://localhost:8000/mcp"
    mcp_auth_token: str = ""
    chat_api_url: str = "http://localhost:8001"
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8000
    model_provider: str = "anthropic"
    model_name: str = "claude-sonnet-4-5"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    groq_api_key: str = ""
    gemini_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    app_timezone: str = "Asia/Kolkata"
    app_title: str = "Equipment Booking Assistant"
    max_chat_messages: int = 10
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Load and cache environment-backed application settings."""
    return Settings()

