import os
from pathlib import Path
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


class Settings(BaseSettings):
    groq_api_key: SecretStr
    groq_model: str = "openai/gpt-oss-120b"
    embedding_model: str = "all-MiniLM-L6-v2"
    data_dir: Path = Path("data")
    log_level: str = "INFO"
    weather_api_timeout: float = 10.0
    rag_top_k: int = 4
    rag_chunk_size: int = 450
    rag_chunk_overlap: int = 60
    enable_flights_mcp: bool = False
    flights_mcp_dir: str = ""
    duffel_api_key_live: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()  # type: ignore[call-arg]