"""
Leverage Tool — Main Entry Point

Startup flow:
  1. Show menu — user picks which pipelines to run this session
  2. Initialize database
  3. Start Telegram bot
  4. Start APScheduler (only for selected pipelines)
  5. Send startup message to Telegram
  6. Run forever until Ctrl+C
"""
import asyncio
import logging
import sys
from telegram.constants import ParseMode

import config
from database.db import init_db
from telegram_bot.bot import create_application
from orchestrator.scheduler import get_scheduler, setup_scheduler
from telegram_bot.handlers import (
    _run_content_pipeline,
    _run_leads_pipeline,
    _run_instagram_pipeline,
    send_hourly_summary,
    send_noon_bundle,
)
from startup_menu import run_menu

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("leverage.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)


def _validate_config():
    errors = []
    if not config.TELEGRAM_BOT_TOKEN:
        errors.append("TELEGRAM_BOT_TOKEN is not set in .env")
    if not config.TELEGRAM_CHAT_ID:
        errors.append("TELEGRAM_CHAT_ID is not set in .env")
    if errors:
        for e in errors:
            logger.error(f"Config error: {e}")
        sys.exit(1)


def _build_startup_message(session_config: dict, ollama_ok: bool, niche: str) -> str:
    pipeline_lines = []
    icons = {"content": "📹", "leads": "🏢", "instagram": "📱"}
    labels = {"content": "Content Pipeline", "leads": "Business Lead Gen", "instagram": "Instagram Leads"}
    hours = {
        "content":   config.CONTENT_PIPELINE_HOUR,
        "leads":     config.LEADS_PIPELINE_HOUR,
        "instagram": config.INSTAGRAM_PIPELINE_HOUR,
    }
    for key in ["content", "leads", "instagram"]:
        if session_config.get(key):
            pipeline_lines.append(
                f"{icons[key]} {labels[key]}: scheduled at {hours[key]}:00"
            )

    pipelines_text = "\n".join(pipeline_lines) if pipeline_lines else "  _None scheduled — manual only_"
    ollama_text = "Online ✅" if ollama_ok else "Offline ❌  — start Ollama before running pipelines"

    return (
        f"*Leverage Tool is online* ✅\n"
        f"─────────────────────────────\n"
        f"Ollama: {ollama_text}\n"
        f"Model: `{config.OLLAMA_MODEL}`\n"
        f"Content Niche: `{niche}`\n\n"
        f"*Active pipelines this session:*\n"
        f"{pipelines_text}\n\n"
        f"Noon bundle: {config.NOON_BUNDLE_HOUR}:00\n"
        f"─────────────────────────────\n"
        f"Use /help for all commands.\n"
        f"Manual triggers: /content  /leads  /instagram"
    )


async def main():
    # ── Step 1: Startup menu ────────────────────────────────────────────────
    # This runs in the terminal before the bot starts
    session_config = run_menu()

    _validate_config()

    # ── Step 2: Database ────────────────────────────────────────────────────
    await init_db()
    logger.info("Database initialized")

    # ── Step 3: Telegram bot ────────────────────────────────────────────────
    app = create_application()
    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)
    logger.info("Telegram bot started")

    # ── Step 4: Scheduler ───────────────────────────────────────────────────
    async def content_job():
        await _run_content_pipeline(app)

    async def leads_job():
        await _run_leads_pipeline(app)

    async def instagram_job():
        await _run_instagram_pipeline(app)

    async def hourly_job():
        await send_hourly_summary(app)

    async def noon_job():
        await send_noon_bundle(app)

    scheduler = get_scheduler()
    setup_scheduler(
        session_config=session_config,
        content_pipeline_fn=content_job,
        leads_pipeline_fn=leads_job,
        instagram_pipeline_fn=instagram_job,
        hourly_summary_fn=hourly_job,
        noon_bundle_fn=noon_job,
    )
    scheduler.start()
    logger.info("Scheduler started")

    # ── Step 5: Startup Telegram message ────────────────────────────────────
    try:
        from reasoning.ollama_client import is_available
        from database.db import get_config
        ollama_ok = await is_available()
        niche = await get_config("content_niche") or "Not set yet"

        msg = _build_startup_message(session_config, ollama_ok, niche)
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=msg,
            parse_mode=ParseMode.MARKDOWN,
        )
    except Exception as e:
        logger.warning(f"Could not send startup message: {e}")

    # ── Step 6: Run forever ──────────────────────────────────────────────────
    logger.info("System running. Press Ctrl+C to stop.")
    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down...")
    finally:
        scheduler.shutdown(wait=False)
        await app.updater.stop()
        await app.stop()
        await app.shutdown()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    asyncio.run(main())
