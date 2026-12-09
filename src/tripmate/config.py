from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    groq_api_key: str
    groq_model: str = "llama-3.3-70b-versatile"
    embedding_model: str = "all-MiniLM-L6-v2"
    data_dir: Path = Path("data")
    log_level: str = "INFO"
    weather_api_timeout: float = 10.0
    rag_top_k: int = 4
    rag_chunk_size: int = 450
    rag_chunk_overlap: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()