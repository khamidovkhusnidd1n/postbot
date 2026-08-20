from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters
from bot.config import is_admin

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle the /start command."""
    user = update.effective_user
    if not is_admin(user.id):
        await update.message.reply_text(
            f"⛔ Kechirasiz, {user.first_name}. Tizim siz uchun yopiq.\n"
            f"Sizning Telegram ID: `{user.id}`. Uni administratorga yuboring."
        )
        return

    # Keyboard layout
    keyboard = [
        ["🚀 Yangi Post"],
        ["📝 Shablonlar", "📜 Jurnallar"],
        ["ℹ️ Tizim Holati"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

    await update.message.reply_text(
        f"👋 Assalomu alaykum, {user.first_name}!\n"
        f"**O'zBA Post Generator** botiga xush kelibsiz.\n\n"
        f"Quyidagi menyudan foydalaning:",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )

async def check_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show current bot and database status."""
    user = update.effective_user
    if not is_admin(user.id):
        return

    from bot.database import db_session
    from bot.models import Template, Post, AuditLog
    
    try:
        templates_count = db_session.query(Template).count()
        posts_count = db_session.query(Post).count()
        logs_count = db_session.query(AuditLog).count()
        status_text = (
            f"ℹ️ **Tizim Holati:**\n"
            f"▪️ Bot: Ishlamoqda ✅\n"
            f"▪️ Ma'lumotlar bazasi (SQLite): Bog'langan 🔌\n\n"
            f"📈 **Statistika:**\n"
            f"▪️ Jami shablonlar: {templates_count} ta\n"
            f"▪️ Jami yaratilgan postlar: {posts_count} ta\n"
            f"▪️ Tizim jurnallari: {logs_count} ta"
        )
    except Exception as e:
        status_text = f"❌ Tizim holatini aniqlashda xatolik yuz berdi: {str(e)}"

    await update.message.reply_text(status_text, parse_mode="Markdown")

async def show_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show the last 10 audit logs."""
    user = update.effective_user
    if not is_admin(user.id):
        return

    from bot.database import db_session
    from bot.models import AuditLog
    
    try:
        logs = db_session.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(10).all()
        if not logs:
            await update.message.reply_text("📜 Hozircha tizim jurnallari bo'sh.")
            return

        text = "📜 **Oxirgi 10 ta tizim jurnali:**\n\n"
        for log in logs:
            time_str = log.timestamp.strftime('%d.%m.%Y %H:%M:%S')
            text += f"▪️ [{time_str}] User `{log.user_id}`: **{log.action}**\n   _{log.details or ''}_\n"
            
        await update.message.reply_text(text, parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Jurnallarni yuklashda xatolik: {str(e)}")

def get_start_handlers():
    """Return command and message handlers for start/status."""
    return [
        CommandHandler("start", start),
        MessageHandler(filters.Regex("^ℹ️ Tizim Holati$"), check_status),
        MessageHandler(filters.Regex("^📜 Jurnallar$"), show_logs)
    ]
