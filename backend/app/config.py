"""Settings, read from environment variables (or a .env file next to the backend folder)."""
import os
from pathlib import Path


def load_env_file(path):
    """KEY=value lines. Variables already set in the environment win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file(Path(__file__).resolve().parent.parent / ".env")


def env(name, default=""):
    return os.environ.get(name, default).strip()


# Supabase (Project Settings -> API). Only the anon/publishable key: every request runs
# with the lawyer's own login token, so Row Level Security decides what they can see.
SUPABASE_URL = env("SUPABASE_URL").rstrip("/")
SUPABASE_ANON_KEY = env("SUPABASE_ANON_KEY")
BUCKET = "case-files"

BACKEND_DIR = Path(__file__).resolve().parent.parent


def data_path(name):
    """A path from .env; a relative one is read from the backend folder."""
    value = env(name)
    if not value:
        return ""
    path = Path(value)
    return str(path if path.is_absolute() else BACKEND_DIR / path)


# Laws files for the search (BOE jsonl, MOJ csv or jsonl) and the folder for the search vectors.
DATA_DIR = data_path("MUIN_DATA_DIR") or str(BACKEND_DIR / "data")
MOJ_PATH = data_path("MUIN_MOJ_PATH")
BOE_PATH = data_path("MUIN_BOE_PATH")

# deep.sa: alEmbedding for the search and Qwen for the answers (same as the RAG notebook).
DEEPSA_API_KEY = env("DEEPSA_API_KEY")
DEEPSA_URL = env("DEEPSA_URL", "https://alapi.deep.sa/v1").rstrip("/")
EMBED_MODEL = env("DEEPSA_EMBED_MODEL", "deep-sa/alEmbedding-2.0")
CHAT_MODEL = env("DEEPSA_CHAT_MODEL", "qwen/qwen3.8-27b")
DEEPSA_MAX_PARALLEL = int(env("DEEPSA_MAX_PARALLEL", "1"))
USE_QUERY_REWRITE = env("USE_QUERY_REWRITE", "true").lower() == "true"


# Kraken OCR: path to the Arabic recognition model (.mlmodel). Empty = scans can't be read yet.
KRAKEN_MODEL = data_path("KRAKEN_MODEL")
# Or read scans on our private Hugging Face Space (ocr_service/), which has more CPU than this server.
# OCR_TOKEN is a Hugging Face access token that can read the Space.
OCR_URL = env("OCR_URL").rstrip("/")
OCR_TOKEN = env("OCR_TOKEN")
# Backup reader for scans: when Kraken fails, finds no text, or is unsure of most words, Claude reads the file.
# Empty = no backup.
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY")
CLAUDE_OCR_MODEL = env("CLAUDE_OCR_MODEL", "claude-sonnet-5-5")

# false = /ask and /ocr need a login (they cost API calls). true = anyone with the site can ask.
ALLOW_GUESTS = env("ALLOW_GUESTS", "false").lower() == "true"

# Websites allowed to call the API from a browser, comma separated.
CORS_ORIGINS = [o.strip() for o in env("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]

HISTORY_TURNS = 6            # memory: last messages of the case sent with a new question
MAX_QUESTION_CHARS = 4000
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ASK_FILES = 10
FILE_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/tiff"}
