import sys
from telegram import Update
from telegram.ext import ApplicationBuilder, TypeHandler, ContextTypes

from bot.config import TELEGRAM_BOT_TOKEN
from bot.database import init_db, db_session
from bot.handlers.start import get_start_handlers
from bot.handlers.template import get_template_handlers
from bot.handlers.generator import get_generator_handlers

# Global middleware to clean up SQLAlchemy sessions after each update
async def cleanup_db_session(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db_session.remove()

def main():
    """Start the bot."""
    if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN == "your_bot_token_here":
        print("ERROR: Please set a valid TELEGRAM_BOT_TOKEN in the .env file.")
        sys.exit(1)

    # 1. Initialize Database
    init_db()

    # 2. Build Telegram Bot Application
    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    # 3. Register Handlers (Order matters: Generator conversation handler has its own filters)
    # Register Generator handlers
    for handler in get_generator_handlers():
        application.add_handler(handler)

    # Register Template handlers
    for handler in get_template_handlers():
        application.add_handler(handler)

    # Register Start/Status handlers
    for handler in get_start_handlers():
        application.add_handler(handler)

    # Register DB Session Cleanup handler in group 1 (will run after group 0 handlers)
    application.add_handler(TypeHandler(Update, cleanup_db_session), group=1)

    # 4. Start the Bot
    print("Bot is starting... Press Ctrl+C to stop.")
    application.run_polling()

if __name__ == '__main__':
    main()
