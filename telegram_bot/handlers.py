"""
All Telegram command handlers and callback query handlers.
Wired into the Application in bot.py.
"""
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from database.db import (
    update_content_idea_status, update_lead_status,
    get_jobs_by_status, get_config, set_config,
)
from orchestrator.queue import (
    get_queue_summary, pause, resume, is_paused,
    mark_approved, mark_rejected,
)
from workers.content.idea_generator import (
    confirm_niche_from_suggestions, is_niche_selection_pending,
)
import config

logger = logging.getLogger(__name__)


def _is_authorized(update: Update) -> bool:
    """Only respond to the owner's chat ID."""
    return update.effective_chat.id == config.TELEGRAM_CHAT_ID


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_authorized(update):
        return
    await update.message.reply_text(
        "*Leverage Tool is running.*\n\n"
        "Commands:\n"
        "/status — System status\n"
        "/queue — Today's job queue\n"
        "/content — Run content pipeline now\n"
        "/leads — Run business lead pipeline now\n"
        "/instagram — Run Instagram creator leads now\n"
        "/pause — Pause all scheduled jobs\n"
        "/resume — Resume scheduled jobs\n"
        "/setniche — Reset content niche\n"
        "/help — Show this message",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_start(update, context)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_authorized(update):
        return
    from reasoning.ollama_client import is_available
    ollama_ok = await is_available()
    niche = await get_config("content_niche") or "Not set"
    location = config.LEADS_LOCATION or "Not set"

    text = (
        f"*System Status*\n"
        f"─────────────────────────\n"
        f"Scheduler: {'PAUSED ⏸' if is_paused() else 'Running ✅'}\n"
        f"Ollama: {'Online ✅' if ollama_ok else 'Offline ❌'}\n"
        f"Content Niche: `{niche}`\n"
        f"Leads Location: `{location}`\n"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def cmd_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_authorized(update):
        return
    summary = await get_queue_summary()
    await update.message.reply_text(summary, parse_mode=ParseMode.MARKDOWN)


async def cmd_pause(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_authorized(update):
        return
    pause()
    await update.message.reply_text("⏸ System paused. No scheduled jobs will run until you /resume.")


async def cmd_resume(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_authorized(update):
        return
    resume()
    await update.message.reply_text("▶️ System resumed.")


async def cmd_setniche(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_authorized(update):
        return
    await set_config("content_niche", "")
    await set_config("niche_selection_pending", "0")
    await update.message.reply_text(
        "Niche cleared. Run /content to start niche selection again."
    )


async def cmd_content(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manually trigger the content pipeline."""
    if not _is_authorized(update):
        return
    await update.message.reply_text("Starting content pipeline...")
    # The actual pipeline is triggered via the bot's data store
    # so it can be called from both scheduler and command
    context.application.create_task(
        _run_content_pipeline(context.application)
    )


async def cmd_leads(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manually trigger the lead gen pipeline."""
    if not _is_authorized(update):
        return
    if not config.LEADS_LOCATION:
        await update.message.reply_text(
            "❌ LEADS\\_LOCATION not set in your .env file. Add your city and restart."
        )
        return
    await update.message.reply_text("Starting lead generation pipeline...")
    context.application.create_task(
        _run_leads_pipeline(context.application)
    )


async def cmd_instagram(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manually trigger the Instagram creator lead pipeline."""
    if not _is_authorized(update):
        return
    await update.message.reply_text(
        "📱 Starting Instagram creator lead pipeline...\n"
        "_Searching for looksmaxxing / self-improvement creators. This takes a few minutes._",
        parse_mode=ParseMode.MARKDOWN,
    )
    context.application.create_task(
        _run_instagram_pipeline(context.application)
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle plain text messages — used for niche selection (user types 1-5)."""
    if not _is_authorized(update):
        return

    text = update.message.text.strip()

    # Check if we're waiting for niche selection
    if await is_niche_selection_pending():
        if text.isdigit() and 1 <= int(text) <= 5:
            choice = int(text)
            niche = await confirm_niche_from_suggestions(choice)
            if niche:
                await update.message.reply_text(
                    f"✅ *Niche saved:* `{niche}`\n\n"
                    f"All future video ideas will be in this niche.\n"
                    f"Running content pipeline now...",
                    parse_mode=ParseMode.MARKDOWN,
                )
                context.application.create_task(
                    _run_content_pipeline(context.application)
                )
            else:
                await update.message.reply_text("Something went wrong saving the niche. Try /setniche.")
        else:
            await update.message.reply_text("Please reply with a number from 1 to 5.")
        return

    await update.message.reply_text(
        "Use /help to see available commands."
    )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline button presses (approve/reject)."""
    query = update.callback_query
    await query.answer()

    if not _is_authorized(update):
        return

    data = query.data  # Format: "approve_idea:123", "reject_idea:123", "approve_lead:456"

    if ":" not in data:
        return

    action, item_id = data.split(":", 1)
    item_id = int(item_id)

    if action == "approve_idea":
        await update_content_idea_status(item_id, "approved")
        await query.edit_message_reply_markup(
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Approved — Generating video...", callback_data="noop")
            ]])
        )
        await query.answer("✅ Approved! Starting Veo generation...")

        # Pull the idea from DB and fire Veo generation in background
        from config import DB_PATH
        import aiosqlite
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM content_ideas WHERE id=?", (item_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    idea = dict(row)
                    from workers.content.opal_automation import run_opal_for_idea
                    context.application.create_task(
                        run_opal_for_idea(idea, context.application)
                    )

    elif action == "reject_idea":
        await update_content_idea_status(item_id, "rejected")
        await query.edit_message_reply_markup(
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("❌ Rejected", callback_data="noop")
            ]])
        )
        await query.answer("❌ Idea rejected.")

    elif action == "approve_lead":
        await update_lead_status(item_id, "approved")
        await query.edit_message_reply_markup(
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Lead Saved", callback_data="noop")
            ]])
        )
        await query.answer("✅ Lead saved!")

    elif action == "reject_lead":
        await update_lead_status(item_id, "rejected")
        await query.edit_message_reply_markup(
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("❌ Skipped", callback_data="noop")
            ]])
        )
        await query.answer("Skipped.")

    elif action == "noop":
        pass


def make_idea_buttons(idea_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Approve", callback_data=f"approve_idea:{idea_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"reject_idea:{idea_id}"),
    ]])


def make_lead_buttons(lead_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Save Lead", callback_data=f"approve_lead:{lead_id}"),
        InlineKeyboardButton("❌ Skip", callback_data=f"reject_lead:{lead_id}"),
    ]])


# ─── Pipeline runners (called from scheduler and commands) ────────────────────

async def _run_content_pipeline(app):
    """Runs the full content pipeline and sends results to Telegram."""
    from orchestrator.queue import enqueue, mark_running, mark_awaiting_approval, mark_failed
    from workers.content.idea_generator import (
        get_saved_niche, run_niche_selection, generate_content_package,
    )
    from workers.content.packager import (
        format_niche_selection_message, format_content_session_header, format_idea_message,
    )

    if is_paused():
        return

    job_id = await enqueue("content")
    await mark_running(job_id)

    try:
        niche = await get_saved_niche()

        if not niche:
            # First-time niche selection
            result = await run_niche_selection()
            niches = result["niches"]
            msg = format_niche_selection_message(niches)
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text=msg,
                parse_mode=ParseMode.MARKDOWN,
            )
            await mark_awaiting_approval(job_id, {"stage": "niche_selection"})
            return

        # Normal run — generate ideas
        ideas = await generate_content_package(job_id)

        if not ideas:
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text="⚠️ Content pipeline ran but generated no ideas. Check Ollama is running.",
            )
            await mark_failed(job_id, "No ideas generated")
            return

        # Send header
        from workers.content.packager import format_idea_message, format_content_session_header
        header = format_content_session_header(niche, len(ideas))
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=header,
            parse_mode=ParseMode.MARKDOWN,
        )

        # Send each idea with approve/reject buttons
        for i, idea in enumerate(ideas, 1):
            msg = format_idea_message(idea, i, len(ideas))
            idea_id = idea.get("db_id", 0)
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text=msg,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=make_idea_buttons(idea_id),
            )

        await mark_awaiting_approval(job_id, {"ideas_count": len(ideas)})

    except Exception as e:
        logger.exception(f"Content pipeline error: {e}")
        await mark_failed(job_id, str(e))
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=f"❌ Content pipeline failed: {e}",
        )


async def _run_leads_pipeline(app):
    """Runs the full lead pipeline and sends results to Telegram."""
    from orchestrator.queue import enqueue, mark_running, mark_awaiting_approval, mark_failed
    from workers.leads.packager import run_lead_pipeline, format_lead_report_header, format_lead_message

    if is_paused():
        return

    job_id = await enqueue("leads")
    await mark_running(job_id)

    try:
        leads = await run_lead_pipeline(job_id)

        if not leads:
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text="⚠️ Lead pipeline ran but found no qualified leads. Try adjusting LEADS\\_CATEGORIES.",
            )
            await mark_failed(job_id, "No leads found")
            return

        # Send header
        header = format_lead_report_header(len(leads), config.LEADS_LOCATION)
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=header,
            parse_mode=ParseMode.MARKDOWN,
        )

        # Send each lead with save/skip buttons
        for i, lead in enumerate(leads[:10], 1):  # Cap at 10 per run
            msg = format_lead_message(lead, i, min(len(leads), 10))
            lead_id = lead.get("db_id", 0)
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text=msg,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=make_lead_buttons(lead_id),
            )

        await mark_awaiting_approval(job_id, {"leads_count": len(leads)})

    except Exception as e:
        logger.exception(f"Lead pipeline error: {e}")
        await mark_failed(job_id, str(e))
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=f"❌ Lead pipeline failed: {e}",
        )


async def send_hourly_summary(app):
    """Send a brief hourly status update."""
    if is_paused():
        return
    summary = await get_queue_summary()
    await app.bot.send_message(
        chat_id=config.TELEGRAM_CHAT_ID,
        text=f"⏱ *Hourly Update*\n{summary}",
        parse_mode=ParseMode.MARKDOWN,
    )


async def send_noon_bundle(app):
    """Send the noon delivery bundle with everything prepared today."""
    from database.db import get_daily_summary
    from workers.leads.packager import format_compact_lead_list
    from config import DB_PATH
    import aiosqlite
    from datetime import datetime

    today = datetime.now().strftime("%Y-%m-%d")

    # Pull today's approved leads
    leads = []
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM leads WHERE created_at LIKE ? ORDER BY opportunity_score DESC",
                (f"{today}%",)
            ) as cursor:
                rows = await cursor.fetchall()
                leads = [dict(r) for r in rows]
    except Exception:
        pass

    # Pull today's approved content ideas
    ideas = []
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM content_ideas WHERE created_at LIKE ? AND status = 'approved'",
                (f"{today}%",)
            ) as cursor:
                rows = await cursor.fetchall()
                ideas = [dict(r) for r in rows]
    except Exception:
        pass

    stats = await get_daily_summary()
    leads_text = format_compact_lead_list(leads)

    ideas_text = "_No approved ideas yet._"
    if ideas:
        lines = ["*Approved Video Ideas:*"]
        for idea in ideas:
            lines.append(f"• {idea.get('title', '?')} ({idea.get('format', '?')})")
        ideas_text = "\n".join(lines)

    # Pull today's Instagram leads
    from workers.instagram.packager import format_compact_instagram_summary
    import json as _json
    ig_tiered = {"HOT": [], "MAYBE": []}
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM leads WHERE created_at LIKE ? AND business_type = 'instagram_creator'",
                (f"{today}%",)
            ) as cursor:
                rows = await cursor.fetchall()
                for r in rows:
                    row = dict(r)
                    try:
                        meta = _json.loads(row.get("notes") or "{}")
                    except Exception:
                        meta = {}
                    tier = meta.get("tier", "MAYBE")
                    entry = {
                        "username": row.get("business_name", "").lstrip("@"),
                        "offer": row.get("service_opportunity", ""),
                        "score": row.get("opportunity_score", 0),
                    }
                    ig_tiered.setdefault(tier, []).append(entry)
    except Exception:
        pass

    ig_text = format_compact_instagram_summary(ig_tiered)

    text = (
        f"📦 *NOON BUNDLE — {datetime.now().strftime('%B %d, %Y')}*\n"
        f"═══════════════════════════\n\n"
        f"{ideas_text}\n\n"
        f"─────────────────────────\n\n"
        f"{leads_text}\n\n"
        f"─────────────────────────\n\n"
        f"{ig_text}\n\n"
        f"─────────────────────────\n"
        f"*Job Summary:*\n"
        f"Completed: {stats.get('completed', 0)}  "
        f"Pending: {stats.get('pending', 0) + stats.get('awaiting_approval', 0)}  "
        f"Failed: {stats.get('failed', 0)}"
    )

    await app.bot.send_message(
        chat_id=config.TELEGRAM_CHAT_ID,
        text=text,
        parse_mode=ParseMode.MARKDOWN,
    )


async def _run_instagram_pipeline(app):
    """Runs the full Instagram creator lead pipeline and sends results to Telegram."""
    from orchestrator.queue import enqueue, mark_running, mark_awaiting_approval, mark_failed
    from workers.instagram.packager import (
        run_instagram_pipeline, format_instagram_report_header, format_creator_card,
    )
    from datetime import datetime

    if is_paused():
        return

    job_id = await enqueue("instagram")
    await mark_running(job_id)

    try:
        tiered = await run_instagram_pipeline(job_id)

        hot   = tiered.get("HOT", [])
        maybe = tiered.get("MAYBE", [])

        if not hot and not maybe:
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text=(
                    "⚠️ Instagram pipeline ran but found no qualified leads.\n"
                    "Try adding more seed creators or broadening search keywords."
                ),
            )
            await mark_failed(job_id, "No qualified leads found")
            return

        # Header
        tier_counts = {"HOT": len(hot), "MAYBE": len(maybe)}
        header = format_instagram_report_header(tier_counts, datetime.now().strftime("%B %d, %Y"))
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=header,
            parse_mode=ParseMode.MARKDOWN,
        )

        # HOT leads first
        if hot:
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text="🔥 *HOT LEADS — Reach out ASAP*",
                parse_mode=ParseMode.MARKDOWN,
            )
            for i, creator in enumerate(hot, 1):
                card = format_creator_card(creator, i)
                await app.bot.send_message(
                    chat_id=config.TELEGRAM_CHAT_ID,
                    text=card,
                    parse_mode=ParseMode.MARKDOWN,
                )

        # MAYBE leads
        if maybe:
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text="🟡 *WORTH A LOOK — Review when you have time*",
                parse_mode=ParseMode.MARKDOWN,
            )
            for i, creator in enumerate(maybe[:5], 1):  # cap at 5 maybes
                card = format_creator_card(creator, i)
                await app.bot.send_message(
                    chat_id=config.TELEGRAM_CHAT_ID,
                    text=card,
                    parse_mode=ParseMode.MARKDOWN,
                )

        await mark_awaiting_approval(job_id, {"hot": len(hot), "maybe": len(maybe)})

    except Exception as e:
        logger.exception(f"Instagram pipeline error: {e}")
        await mark_failed(job_id, str(e))
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=f"❌ Instagram pipeline failed: {e}",
        )
