"""SQLite storage for everything Rez remembers between restarts."""

from __future__ import annotations

import copy
import json
import logging
import time
from pathlib import Path
from typing import Any

import aiosqlite

from . import config

log = logging.getLogger("rez.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    balance INTEGER NOT NULL,
    total_earned INTEGER NOT NULL DEFAULT 0,
    total_spent INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory (
    user_id INTEGER NOT NULL,
    item TEXT NOT NULL,
    qty INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, item)
);
CREATE TABLE IF NOT EXISTS cooldowns (
    user_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    expires_at REAL NOT NULL,
    PRIMARY KEY (user_id, key)
);
CREATE TABLE IF NOT EXISTS levels (
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    xp INTEGER NOT NULL DEFAULT 0,
    level INTEGER NOT NULL DEFAULT 0,
    messages INTEGER NOT NULL DEFAULT 0,
    last_xp_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, user_id)
);
CREATE TABLE IF NOT EXISTS guild_config (
    guild_id INTEGER PRIMARY KEY,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
    guild_id INTEGER NOT NULL,
    case_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    moderator_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL,
    active INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (guild_id, case_id)
);
CREATE INDEX IF NOT EXISTS idx_cases_user ON cases (guild_id, user_id);
CREATE TABLE IF NOT EXISTS giveaways (
    message_id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    host_id INTEGER NOT NULL,
    prize TEXT NOT NULL,
    winners INTEGER NOT NULL,
    end_at REAL NOT NULL,
    ended INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS giveaway_entries (
    message_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (message_id, user_id)
);
CREATE TABLE IF NOT EXISTS tickets (
    guild_id INTEGER NOT NULL,
    ticket_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL UNIQUE,
    owner_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at REAL NOT NULL,
    closed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, ticket_id)
);
CREATE TABLE IF NOT EXISTS lockdowns (
    guild_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    previous TEXT NOT NULL,
    PRIMARY KEY (guild_id, channel_id)
);
CREATE TABLE IF NOT EXISTS security_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    user_id INTEGER,
    detail TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_time ON security_events (created_at);
"""

DEFAULT_GUILD_CONFIG: dict[str, Any] = {
    "prefix": None,
    "log_channel": None,
    "automod": {
        "enabled": False,
        "spam": True,
        "spam_messages": 6,
        "spam_seconds": 5,
        "duplicates": True,
        "mentions": True,
        "max_mentions": 5,
        "invites": True,
        "links": False,
        "allowed_domains": ["tenor.com", "giphy.com", "youtube.com", "youtu.be", "discord.com"],
        "caps": False,
        "caps_percent": 75,
        "scam": True,
        "bad_words": [],
        "punishment": "timeout",
        "timeout_minutes": 10,
        "exempt_roles": [],
        "exempt_channels": [],
    },
    "antiraid": {
        "enabled": False,
        "join_threshold": 8,
        "join_seconds": 10,
        "action": "lockdown",
        "raid_minutes": 10,
        "min_account_age_days": 0,
    },
    "antinuke": {
        "enabled": False,
        "threshold": 3,
        "seconds": 10,
        "punishment": "strip",
        "whitelist": [],
        "block_bots": False,
    },
    "verification": {"enabled": False, "role": None, "channel": None},
    "warnings": {"threshold": 3, "action": "timeout", "timeout_minutes": 60},
    "levels": {"enabled": True, "announce": True},
    "autorole": None,
    "tickets": {"category": None, "staff_role": None},
}


def _merge(defaults: dict, data: dict) -> dict:
    out = copy.deepcopy(defaults)
    for key, value in data.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.conn: aiosqlite.Connection | None = None
        self._configs: dict[int, dict] = {}

    # ── lifecycle ──────────────────────────────────────────
    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.execute("PRAGMA foreign_keys=ON")
        await self.conn.executescript(SCHEMA)
        await self.conn.commit()
        await self._migrate_legacy_json()
        log.info("Database ready at %s", self.path)

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()
            self.conn = None

    async def _migrate_legacy_json(self) -> None:
        """Import balances from the old bank_data.json once."""
        src = config.LEGACY_JSON
        if not src.exists() or await self.get_meta("legacy_json_imported"):
            return
        try:
            data = json.loads(src.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("Could not read legacy %s: %s", src.name, exc)
            return
        now = time.time()
        for uid, user in data.items():
            if not str(uid).isdigit():
                continue
            await self.conn.execute(
                "INSERT OR IGNORE INTO users (user_id, balance, total_earned, total_spent, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (int(uid), int(user.get("balance", config.STARTING_BALANCE)),
                 int(user.get("total_earned", 0)), int(user.get("total_spent", 0)), now),
            )
        await self.set_meta("legacy_json_imported", "1")
        log.info("Imported %d users from legacy %s", len(data), src.name)

    # ── helpers ────────────────────────────────────────────
    async def fetchone(self, sql: str, *args) -> aiosqlite.Row | None:
        async with self.conn.execute(sql, args) as cur:
            return await cur.fetchone()

    async def fetchall(self, sql: str, *args) -> list[aiosqlite.Row]:
        async with self.conn.execute(sql, args) as cur:
            return list(await cur.fetchall())

    async def execute(self, sql: str, *args) -> int:
        cur = await self.conn.execute(sql, args)
        await self.conn.commit()
        return cur.rowcount

    # ── meta ───────────────────────────────────────────────
    async def get_meta(self, key: str) -> str | None:
        row = await self.fetchone("SELECT value FROM meta WHERE key = ?", key)
        return row["value"] if row else None

    async def set_meta(self, key: str, value: str) -> None:
        await self.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            key, value,
        )

    # ── guild config ───────────────────────────────────────
    async def guild_config(self, guild_id: int) -> dict:
        if guild_id not in self._configs:
            row = await self.fetchone("SELECT data FROM guild_config WHERE guild_id = ?", guild_id)
            stored = json.loads(row["data"]) if row else {}
            self._configs[guild_id] = _merge(DEFAULT_GUILD_CONFIG, stored)
        return self._configs[guild_id]

    def cached_config(self, guild_id: int) -> dict | None:
        return self._configs.get(guild_id)

    async def save_guild_config(self, guild_id: int, data: dict) -> None:
        self._configs[guild_id] = data
        await self.execute(
            "INSERT INTO guild_config (guild_id, data) VALUES (?, ?)"
            " ON CONFLICT(guild_id) DO UPDATE SET data = excluded.data",
            guild_id, json.dumps(data),
        )

    async def preload_configs(self) -> None:
        for row in await self.fetchall("SELECT guild_id, data FROM guild_config"):
            self._configs[row["guild_id"]] = _merge(DEFAULT_GUILD_CONFIG, json.loads(row["data"]))

    # ── economy ────────────────────────────────────────────
    async def ensure_user(self, user_id: int) -> aiosqlite.Row:
        await self.conn.execute(
            "INSERT OR IGNORE INTO users (user_id, balance, created_at) VALUES (?, ?, ?)",
            (user_id, config.STARTING_BALANCE, time.time()),
        )
        await self.conn.commit()
        return await self.fetchone("SELECT * FROM users WHERE user_id = ?", user_id)

    async def balance(self, user_id: int) -> int:
        return (await self.ensure_user(user_id))["balance"]

    async def add_money(self, user_id: int, amount: int, *, earned: bool = True) -> int:
        await self.ensure_user(user_id)
        await self.execute(
            "UPDATE users SET balance = balance + ?, total_earned = total_earned + ? WHERE user_id = ?",
            amount, amount if earned else 0, user_id,
        )
        return await self.balance(user_id)

    async def take_money(self, user_id: int, amount: int, *, spent: bool = True) -> bool:
        """Atomically remove money. Returns False (and changes nothing) if funds are short."""
        await self.ensure_user(user_id)
        changed = await self.execute(
            "UPDATE users SET balance = balance - ?, total_spent = total_spent + ?"
            " WHERE user_id = ? AND balance >= ?",
            amount, amount if spent else 0, user_id, amount,
        )
        return changed == 1

    async def take_up_to(self, user_id: int, amount: int) -> int:
        """Remove as much as possible up to amount; returns what was removed."""
        bal = await self.balance(user_id)
        actual = max(0, min(amount, bal))
        if actual and not await self.take_money(user_id, actual):
            return 0
        return actual

    async def set_balance(self, user_id: int, amount: int) -> None:
        await self.ensure_user(user_id)
        await self.execute("UPDATE users SET balance = ? WHERE user_id = ?", amount, user_id)

    async def top_balances(self, limit: int = 10) -> list[aiosqlite.Row]:
        return await self.fetchall(
            "SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT ?", limit
        )

    async def economy_stats(self) -> dict:
        row = await self.fetchone(
            "SELECT COUNT(*) AS n, COALESCE(SUM(balance), 0) AS total,"
            " COALESCE(AVG(balance), 0) AS avg FROM users"
        )
        return {"total_users": row["n"], "total_coins": row["total"], "avg_balance": row["avg"]}

    async def reset_user(self, user_id: int) -> None:
        for table in ("users", "inventory", "cooldowns", "levels"):
            await self.conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        await self.conn.commit()

    # ── inventory ──────────────────────────────────────────
    async def inventory(self, user_id: int) -> dict[str, int]:
        rows = await self.fetchall(
            "SELECT item, qty FROM inventory WHERE user_id = ? AND qty > 0", user_id
        )
        return {r["item"]: r["qty"] for r in rows}

    async def give_item(self, user_id: int, item: str, qty: int = 1) -> None:
        await self.execute(
            "INSERT INTO inventory (user_id, item, qty) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id, item) DO UPDATE SET qty = qty + excluded.qty",
            user_id, item, qty,
        )

    async def use_item(self, user_id: int, item: str) -> bool:
        changed = await self.execute(
            "UPDATE inventory SET qty = qty - 1 WHERE user_id = ? AND item = ? AND qty > 0",
            user_id, item,
        )
        return changed == 1

    async def has_item(self, user_id: int, item: str) -> bool:
        row = await self.fetchone(
            "SELECT qty FROM inventory WHERE user_id = ? AND item = ?", user_id, item
        )
        return bool(row and row["qty"] > 0)

    # ── cooldowns ──────────────────────────────────────────
    async def cooldown_left(self, user_id: int, key: str) -> float:
        row = await self.fetchone(
            "SELECT expires_at FROM cooldowns WHERE user_id = ? AND key = ?", user_id, key
        )
        return max(0.0, row["expires_at"] - time.time()) if row else 0.0

    async def set_cooldown(self, user_id: int, key: str, seconds: float) -> None:
        await self.execute(
            "INSERT INTO cooldowns (user_id, key, expires_at) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id, key) DO UPDATE SET expires_at = excluded.expires_at",
            user_id, key, time.time() + seconds,
        )

    # ── levels ─────────────────────────────────────────────
    async def level_row(self, guild_id: int, user_id: int) -> aiosqlite.Row:
        await self.conn.execute(
            "INSERT OR IGNORE INTO levels (guild_id, user_id) VALUES (?, ?)", (guild_id, user_id)
        )
        await self.conn.commit()
        return await self.fetchone(
            "SELECT * FROM levels WHERE guild_id = ? AND user_id = ?", guild_id, user_id
        )

    async def save_level(self, guild_id: int, user_id: int, xp: int, level: int,
                         messages: int, last_xp_at: float) -> None:
        await self.execute(
            "UPDATE levels SET xp = ?, level = ?, messages = ?, last_xp_at = ?"
            " WHERE guild_id = ? AND user_id = ?",
            xp, level, messages, last_xp_at, guild_id, user_id,
        )

    async def level_leaderboard(self, guild_id: int, limit: int = 10) -> list[aiosqlite.Row]:
        return await self.fetchall(
            "SELECT user_id, xp, level FROM levels WHERE guild_id = ? ORDER BY xp DESC LIMIT ?",
            guild_id, limit,
        )

    # ── moderation cases ───────────────────────────────────
    async def add_case(self, guild_id: int, user_id: int, moderator_id: int, action: str,
                       reason: str, expires_at: float | None = None) -> int:
        row = await self.fetchone(
            "SELECT COALESCE(MAX(case_id), 0) + 1 AS next FROM cases WHERE guild_id = ?", guild_id
        )
        case_id = row["next"]
        await self.execute(
            "INSERT INTO cases (guild_id, case_id, user_id, moderator_id, action, reason, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            guild_id, case_id, user_id, moderator_id, action, reason, time.time(), expires_at,
        )
        return case_id

    async def get_case(self, guild_id: int, case_id: int) -> aiosqlite.Row | None:
        return await self.fetchone(
            "SELECT * FROM cases WHERE guild_id = ? AND case_id = ?", guild_id, case_id
        )

    async def user_cases(self, guild_id: int, user_id: int, limit: int = 15) -> list[aiosqlite.Row]:
        return await self.fetchall(
            "SELECT * FROM cases WHERE guild_id = ? AND user_id = ? ORDER BY case_id DESC LIMIT ?",
            guild_id, user_id, limit,
        )

    async def active_warnings(self, guild_id: int, user_id: int) -> int:
        row = await self.fetchone(
            "SELECT COUNT(*) AS n FROM cases WHERE guild_id = ? AND user_id = ?"
            " AND action = 'warn' AND active = 1",
            guild_id, user_id,
        )
        return row["n"]

    async def clear_warnings(self, guild_id: int, user_id: int) -> int:
        return await self.execute(
            "UPDATE cases SET active = 0 WHERE guild_id = ? AND user_id = ? AND action = 'warn' AND active = 1",
            guild_id, user_id,
        )

    async def deactivate_case(self, guild_id: int, case_id: int) -> bool:
        return await self.execute(
            "UPDATE cases SET active = 0 WHERE guild_id = ? AND case_id = ? AND active = 1",
            guild_id, case_id,
        ) == 1

    async def expired_tempbans(self) -> list[aiosqlite.Row]:
        return await self.fetchall(
            "SELECT * FROM cases WHERE action = 'tempban' AND active = 1 AND expires_at <= ?",
            time.time(),
        )

    # ── security events ────────────────────────────────────
    async def add_event(self, guild_id: int, kind: str, user_id: int | None, detail: str) -> None:
        await self.execute(
            "INSERT INTO security_events (guild_id, kind, user_id, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            guild_id, kind, user_id, detail[:500], time.time(),
        )

    async def security_stats(self) -> dict:
        total = await self.fetchone("SELECT COUNT(*) AS n FROM security_events")
        day = await self.fetchone(
            "SELECT COUNT(*) AS n FROM security_events WHERE created_at >= ?", time.time() - 86400
        )
        kinds = await self.fetchall(
            "SELECT kind, COUNT(*) AS n FROM security_events GROUP BY kind ORDER BY n DESC"
        )
        recent = await self.fetchall(
            "SELECT kind, created_at FROM security_events ORDER BY id DESC LIMIT 8"
        )
        cases = await self.fetchone("SELECT COUNT(*) AS n FROM cases")
        return {
            "total": total["n"],
            "last24h": day["n"],
            "byKind": {r["kind"]: r["n"] for r in kinds},
            "recent": [{"kind": r["kind"], "at": r["created_at"]} for r in recent],
            "cases": cases["n"],
        }
