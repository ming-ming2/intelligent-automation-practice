import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
DATA = ROOT / "data"
RUNTIME = DATA / "runtime"
RUNTIME.mkdir(parents=True, exist_ok=True)
SNAPSHOTS = DATA / "snapshots"
OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
ETHERSCAN_KEY = os.getenv("ETHERSCAN_API_KEY", "")
