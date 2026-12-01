"""Process-wide settings read from the environment (.env)."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv()


def _ids(value: str) -> set[int]:
    return {int(x) for x in value.replace(" ", "").split(",") if x.isdigit()}


def _bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


TOKEN = os.getenv("DISCORD_TOKEN", "")
DEFAULT_PREFIX = os.getenv("PREFIX", "!")
OWNER_IDS = _ids(os.getenv("OWNER_IDS", "972405071902023711"))

DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "rez.db"))
LEGACY_JSON = BASE_DIR / "bank_data.json"

API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "3001"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*")

SYNC_COMMANDS = _bool(os.getenv("SYNC_COMMANDS"), True)
DEV_GUILD_ID = int(os.getenv("DEV_GUILD_ID", "0") or 0)

VERSION = "3.0.0"

STARTING_BALANCE = 1000
