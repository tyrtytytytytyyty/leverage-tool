import aiosqlite
import json
import os
from datetime import datetime
from config import DB_PATH

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    payload TEXT DEFAULT '{}',
    result TEXT DEFAULT '{}',
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    telegram_message_id INTEGER
);

CREATE TABLE IF NOT EXISTS app_config (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS content_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER,
    niche TEXT,
    title TEXT,
    hook TEXT,
    script_outline TEXT,
    format TEXT,
    trend_source TEXT,
    status TEXT DEFAULT 'pending',
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (job_id) REFERENCES jobs(id)
);

CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER,
    business_name TEXT,
    business_type TEXT,
    location TEXT,
    website TEXT,
    phone TEXT,
    rating REAL,
    review_count INTEGER,
    service_opportunity TEXT,
    opportunity_score INTEGER,
    notes TEXT,
    status TEXT DEFAULT 'pending',
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (job_id) REFERENCES jobs(id)
);
"""


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def create_job(job_type: str, payload: dict = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO jobs (job_type, status, payload) VALUES (?, 'pending', ?)",
            (job_type, json.dumps(payload or {}))
        )
        await db.commit()
        return cursor.lastrowid


async def update_job(job_id: int, status: str, result: dict = None, telegram_message_id: int = None):
    async with aiosqlite.connect(DB_PATH) as db:
        if telegram_message_id is not None:
            await db.execute(
                "UPDATE jobs SET status=?, result=?, updated_at=datetime('now'), telegram_message_id=? WHERE id=?",
                (status, json.dumps(result or {}), telegram_message_id, job_id)
            )
        else:
            await db.execute(
                "UPDATE jobs SET status=?, result=?, updated_at=datetime('now') WHERE id=?",
                (status, json.dumps(result or {}), job_id)
            )
        await db.commit()


async def get_job(job_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                d = dict(row)
                d["payload"] = json.loads(d["payload"])
                d["result"] = json.loads(d["result"])
                return d
    return None


async def get_jobs_by_status(status: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM jobs WHERE status=? ORDER BY created_at DESC", (status,)) as cursor:
            rows = await cursor.fetchall()
            result = []
            for row in rows:
                d = dict(row)
                d["payload"] = json.loads(d["payload"])
                d["result"] = json.loads(d["result"])
                result.append(d)
            return result


async def get_daily_summary() -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT status, COUNT(*) as count FROM jobs WHERE created_at LIKE ? GROUP BY status",
            (f"{today}%",)
        ) as cursor:
            rows = await cursor.fetchall()
            return {row[0]: row[1] for row in rows}


async def set_config(key: str, value: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO app_config (key, value) VALUES (?, ?)",
            (key, value)
        )
        await db.commit()


async def get_config(key: str) -> str | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT value FROM app_config WHERE key=?", (key,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None


async def save_content_idea(job_id: int, idea: dict) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """INSERT INTO content_ideas (job_id, niche, title, hook, script_outline, format, trend_source)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (job_id, idea.get("niche"), idea.get("title"), idea.get("hook"),
             idea.get("script_outline"), idea.get("format"), idea.get("trend_source"))
        )
        await db.commit()
        return cursor.lastrowid


async def update_content_idea_status(idea_id: int, status: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE content_ideas SET status=? WHERE id=?", (status, idea_id))
        await db.commit()


async def save_lead(job_id: int, lead: dict) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """INSERT INTO leads (job_id, business_name, business_type, location, website, phone,
               rating, review_count, service_opportunity, opportunity_score, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (job_id, lead.get("business_name"), lead.get("business_type"), lead.get("location"),
             lead.get("website"), lead.get("phone"), lead.get("rating"), lead.get("review_count"),
             lead.get("service_opportunity"), lead.get("opportunity_score"), lead.get("notes"))
        )
        await db.commit()
        return cursor.lastrowid


async def update_lead_status(lead_id: int, status: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE leads SET status=? WHERE id=?", (status, lead_id))
        await db.commit()
