from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    openai_api_key: str = ""
    openai_model: str = "gpt-5-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    police_api_mode: Literal["mock", "live"] = "mock"
    police_api_mock_result: Literal["normal", "empty", "error", "rate_limited"] = "normal"
    safe182_esntl_id: str = ""
    safe182_auth_key: str = ""

    official_docs_dir: Path = DATA_DIR / "official_docs"
    chroma_dir: Path = DATA_DIR / "chroma"
    mock_dir: Path = DATA_DIR / "mock"
    checkpoint_db: Path = DATA_DIR / "checkpoints.sqlite"
    case_db: Path = DATA_DIR / "cases.sqlite"
    console_dist: Path = PROJECT_ROOT / "console" / "dist"

    chunk_size: int = 700
    chunk_overlap: int = 100
    retrieval_top_k: int = 4


settings = Settings()
