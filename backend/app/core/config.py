from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    project_name: str = "agent-system"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://agent:agent@localhost:5432/agent_system"
    openai_api_key: str = ""
    embedding_provider: str = "local_hash"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 128
    storage_root: str = "storage"
    default_access_scope: str = "community"
    chunk_size_chars: int = 900
    chunk_overlap_chars: int = 150
    search_top_k: int = 5
    object_storage_endpoint: str = "http://localhost:9000"
    object_storage_bucket: str = "agent-system"
    frontend_origin: str = "http://localhost:3000"
    guild_os_api_key: str = ""
    guild_os_api_base_url: str = "http://localhost:8000/api/v1"
    discord_bot_token: str = ""
    discord_guild_id: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
