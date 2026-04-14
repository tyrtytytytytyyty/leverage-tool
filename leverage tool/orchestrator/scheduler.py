"""
APScheduler setup. All pipelines are wired here.
Runs inside the asyncio event loop alongside the Telegram bot.
Only schedules jobs for pipelines that were enabled at startup.
"""
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
import config

logger = logging.getLogger(__name__)

_scheduler = AsyncIOScheduler(timezone="America/Chicago")  # Change to your timezone


def get_scheduler() -> AsyncIOScheduler:
    return _scheduler


def setup_scheduler(
    session_config: dict,
    content_pipeline_fn,
    leads_pipeline_fn,
    instagram_pipeline_fn,
    hourly_summary_fn,
    noon_bundle_fn,
):
    """
    session_config: {"content": bool, "leads": bool, "instagram": bool}
    Only adds scheduled jobs for enabled pipelines.
    """
    enabled = []

    if session_config.get("content"):
        _scheduler.add_job(
            content_pipeline_fn,
            CronTrigger(hour=config.CONTENT_PIPELINE_HOUR, minute=0),
            id="content_pipeline",
            name="Daily Content Pipeline",
            replace_existing=True,
            misfire_grace_time=300,
        )
        enabled.append(f"content@{config.CONTENT_PIPELINE_HOUR}:00")

    if session_config.get("leads"):
        _scheduler.add_job(
            leads_pipeline_fn,
            CronTrigger(hour=config.LEADS_PIPELINE_HOUR, minute=0),
            id="leads_pipeline",
            name="Daily Business Leads Pipeline",
            replace_existing=True,
            misfire_grace_time=300,
        )
        enabled.append(f"leads@{config.LEADS_PIPELINE_HOUR}:00")

    if session_config.get("instagram"):
        _scheduler.add_job(
            instagram_pipeline_fn,
            CronTrigger(hour=config.INSTAGRAM_PIPELINE_HOUR, minute=0),
            id="instagram_pipeline",
            name="Daily Instagram Creator Leads",
            replace_existing=True,
            misfire_grace_time=300,
        )
        enabled.append(f"instagram@{config.INSTAGRAM_PIPELINE_HOUR}:00")

    # Hourly summary — always on
    _scheduler.add_job(
        hourly_summary_fn,
        IntervalTrigger(hours=1),
        id="hourly_summary",
        name="Hourly Summary",
        replace_existing=True,
    )

    # Noon bundle — always on
    _scheduler.add_job(
        noon_bundle_fn,
        CronTrigger(hour=config.NOON_BUNDLE_HOUR, minute=0),
        id="noon_bundle",
        name="Noon Delivery Bundle",
        replace_existing=True,
        misfire_grace_time=300,
    )

    if enabled:
        logger.info(f"Scheduler configured — {', '.join(enabled)}")
    else:
        logger.info("Scheduler running with no pipelines scheduled (manual-only mode)")


def add_one_time_job(fn, run_date, job_id: str = None):
    """Schedule a function to run once at a specific datetime."""
    _scheduler.add_job(fn, "date", run_date=run_date, id=job_id, replace_existing=True)
