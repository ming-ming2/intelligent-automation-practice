from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
load_dotenv(ROOT / '.env')

@dataclass(frozen=True)
class Settings:
    openai_model: str = os.getenv('OPENAI_MODEL', 'gpt-5-mini')
    embedding_model: str = os.getenv('OPENAI_EMBEDDING_MODEL', 'text-embedding-3-small')
    github_token: str = os.getenv('GITHUB_TOKEN', '')
    chunk_size: int = int(os.getenv('CHUNK_SIZE', '900'))
    chunk_overlap: int = int(os.getenv('CHUNK_OVERLAP', '150'))
    top_k: int = int(os.getenv('RETRIEVAL_TOP_K', '6'))
    candidate_k: int = int(os.getenv('CANDIDATE_K', '20'))

settings = Settings()
REPO = 'streamlit/streamlit'
