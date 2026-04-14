"""
Telegram Application setup.
Creates the bot, registers all handlers, and returns the Application instance.
"""
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)
import config
from telegram_bot.handlers import (
    cmd_start, cmd_help, cmd_status, cmd_queue,
    cmd_pause, cmd_resume, cmd_content, cmd_leads, cmd_setniche,
    cmd_instagram, handle_text, handle_callback,
)


def create_application() -> Application:
    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    # Commands
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("queue", cmd_queue))
    app.add_handler(CommandHandler("pause", cmd_pause))
    app.add_handler(CommandHandler("resume", cmd_resume))
    app.add_handler(CommandHandler("content", cmd_content))
    app.add_handler(CommandHandler("leads", cmd_leads))
    app.add_handler(CommandHandler("setniche", cmd_setniche))
    app.add_handler(CommandHandler("instagram", cmd_instagram))

    # Inline button callbacks
    app.add_handler(CallbackQueryHandler(handle_callback))

    # Plain text messages (for niche selection: user types 1-5)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    return app
