from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CHROMA_DIR = DATA_DIR / "chroma"
CHAT_DB = DATA_DIR / "chat.sqlite"
CHECKPOINT_DB = DATA_DIR / "checkpoints.sqlite"

SUMMARY_TOKEN_LIMIT = 2000
KEEP_RECENT_TURNS = 4
MEMORY_TOP_K = 3
EMBED_MODEL = "gemini-embedding-001"
CHAT_MODEL = "gemini-3.5-flash-lite"