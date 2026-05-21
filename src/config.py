from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://docuser:docpass@db:5432/docdb"
    INPUT_DIR: str = "/app/input"
    USE_GPU: bool = True
    OCR_LANGUAGES: List[str] = ["ru", "en"]
    SCAN_INTERVAL_SEC: int = 60
    OCR_DPI: int = 300
    LOG_LEVEL: str = "INFO"
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000

    model_config = {"env_file": ".env"}


settings = Settings()
