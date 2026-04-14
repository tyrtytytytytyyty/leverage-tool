"""
Job queue state machine.
States: pending → running → awaiting_approval → approved/rejected → completed/failed
"""
import asyncio
import logging
from database.db import create_job, update_job, get_jobs_by_status, get_daily_summary

logger = logging.getLogger(__name__)

# Global flag to pause the system
_paused = False


def is_paused() -> bool:
    return _paused


def pause():
    global _paused
    _paused = True
    logger.info("System paused")


def resume():
    global _paused
    _paused = False
    logger.info("System resumed")


async def enqueue(job_type: str, payload: dict = None) -> int:
    job_id = await create_job(job_type, payload)
    logger.info(f"Enqueued job {job_id} [{job_type}]")
    return job_id


async def mark_running(job_id: int):
    await update_job(job_id, "running")


async def mark_awaiting_approval(job_id: int, result: dict, telegram_message_id: int = None):
    await update_job(job_id, "awaiting_approval", result, telegram_message_id)


async def mark_approved(job_id: int):
    await update_job(job_id, "approved")
    logger.info(f"Job {job_id} approved")


async def mark_rejected(job_id: int):
    await update_job(job_id, "rejected")
    logger.info(f"Job {job_id} rejected")


async def mark_completed(job_id: int, result: dict = None):
    await update_job(job_id, "completed", result)
    logger.info(f"Job {job_id} completed")


async def mark_failed(job_id: int, error: str = ""):
    await update_job(job_id, "failed", {"error": error})
    logger.error(f"Job {job_id} failed: {error}")


async def get_queue_summary() -> str:
    stats = await get_daily_summary()
    lines = ["*Queue Status (Today)*"]
    order = ["pending", "running", "awaiting_approval", "approved", "rejected", "completed", "failed"]
    labels = {
        "pending": "Pending",
        "running": "Running",
        "awaiting_approval": "Awaiting Your Approval",
        "approved": "Approved",
        "rejected": "Rejected",
        "completed": "Completed",
        "failed": "Failed",
    }
    for state in order:
        count = stats.get(state, 0)
        if count > 0:
            lines.append(f"  {labels[state]}: {count}")
    if len(lines) == 1:
        lines.append("  No jobs today yet.")
    lines.append(f"\nSystem: {'PAUSED' if _paused else 'Running'}")
    return "\n".join(lines)
