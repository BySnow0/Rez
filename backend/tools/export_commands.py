"""Write the command catalog to frontend/src/data/commands.json (the website's offline fallback).

Run after adding or changing commands:  python tools/export_commands.py
It loads every cog without logging in, so no token is needed.
"""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
os.environ["SYNC_COMMANDS"] = "0"
os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "export.db")

from core.bot import EXTENSIONS, RezBot  # noqa: E402

OUT = BACKEND.parent / "frontend" / "src" / "data" / "commands.json"


async def main() -> None:
    bot = RezBot()
    await bot.db.connect()
    try:
        for ext in EXTENSIONS:
            await bot.load_extension(f"cogs.{ext}")
        catalog = bot.command_catalog()
        OUT.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {len(catalog)} commands to {OUT}")
    finally:
        await bot.db.close()
        os._exit(0)  # background task loops are not running; exit without waiting for them


if __name__ == "__main__":
    asyncio.run(main())
