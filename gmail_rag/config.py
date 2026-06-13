"""Central configuration. Paths are relative to the project root."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CHROMA_DIR = DATA_DIR / "chroma"
STATE_FILE = DATA_DIR / "state.json"
CREDENTIALS_FILE = PROJECT_ROOT / "credentials.json"  # downloaded from Google Cloud
TOKEN_FILE = DATA_DIR / "token.json"                  # created on first auth

GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # local, CPU-friendly
COLLECTION_NAME = "emails"

CHUNK_SIZE = 1200      # characters (~250 tokens, fits MiniLM's window)
CHUNK_OVERLAP = 150    # characters

SYNC_INTERVAL_SECONDS = 180  # poll every 3 minutes
QUERY_TOP_K = 8
