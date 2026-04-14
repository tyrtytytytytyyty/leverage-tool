"""
Global config — single source of truth for the entire project.

All files import from here:
    from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

Values come from your .env file. Fill that in once and everything works.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ── Telegram ─────────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: int   = int(os.getenv("TELEGRAM_CHAT_ID", "0"))

# ── Ollama (local LLM) ────────────────────────────────────────────────────────
OLLAMA_HOST:  str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2")

# ── Lead Generation ───────────────────────────────────────────────────────────
LEADS_LOCATION:     str       = os.getenv("LEADS_LOCATION", "")
LEADS_CATEGORIES:   list[str] = [c.strip() for c in os.getenv("LEADS_CATEGORIES", "restaurants,salons,gyms").split(",")]
LEADS_PER_CATEGORY: int       = int(os.getenv("LEADS_PER_CATEGORY", "5"))

# ── Schedule ──────────────────────────────────────────────────────────────────
CONTENT_PIPELINE_HOUR:   int = int(os.getenv("CONTENT_PIPELINE_HOUR",   "7"))
LEADS_PIPELINE_HOUR:     int = int(os.getenv("LEADS_PIPELINE_HOUR",     "8"))
INSTAGRAM_PIPELINE_HOUR: int = int(os.getenv("INSTAGRAM_PIPELINE_HOUR", "9"))
NOON_BUNDLE_HOUR:        int = int(os.getenv("NOON_BUNDLE_HOUR",        "12"))

# ── Paths (derived, don't touch) ──────────────────────────────────────────────
BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
DB_PATH     = os.path.join(BASE_DIR, "data",    "leverage.db")
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")
