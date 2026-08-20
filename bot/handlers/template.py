from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters
)
from bot.config import is_admin
from bot.database import db_session
from bot.models import Template, AuditLog
from bot.utils import get_template_variables

# Conversation states
ADD_TEMPLATE_NAME, ADD_TEMPLATE_CONTENT = range(2)

async def list_templates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all available templates."""
    user = update.effective_user
    if not is_admin(user.id):
        return

    templates = db_session.query(Template).all()
    if not templates:
        keyboard = [["➕ Yangi Shablon Qo'shish"], ["🔙 Orqaga"]]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text(
            "📭 Hozircha hech qanday shablon yaratilmagan.",
            reply_markup=reply_markup
        )
        return

    keyboard = [["➕ Yangi Shablon Qo'shish"], ["🔙 Orqaga"]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        "📝 Quyidagi shablonlardan birini tanlang yoki yangisini qo'shing:",
        reply_markup=reply_markup
    )

    for temp in templates:
        variables = get_template_variables(temp.content)
        vars_str = ", ".join([f"{{{v}}}" for v in variables]) if variables else "yo'q"
        
        text = (
            f"📌 **Nomi:** {temp.name}\n"
            f"✍️ **O'zgaruvchilar:** {vars_str}\n\n"
            f"📄 **Matn:**\n`{temp.content}`"
        )
        
        # Inline keyboard to delete
        inline_keyboard = [
            [InlineKeyboardButton("❌ O'chirish", callback_data=f"del_tpl_{temp.id}")]
        ]
        inline_markup = InlineKeyboardMarkup(inline_keyboard)
        
        await update.message.reply_text(
            text,
            reply_markup=inline_markup,
            parse_mode="Markdown"
        )

async def delete_template_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle delete template inline button click."""
    query = update.callback_query
    user = query.from_user
    if not is_admin(user.id):
        await query.answer("Ruxsat berilmagan!", show_alert=True)
        return

    await query.answer()
    
    # Extract template ID
    template_id = int(query.data.split("_")[2])
    template = db_session.query(Template).filter(Template.id == template_id).first()
    
    if template:
        name = template.name
        db_session.delete(template)
        # Log action
        log = AuditLog(user_id=user.id, action="DELETE_TEMPLATE", details=f"Deleted template: {name}")
        db_session.add(log)
        db_session.commit()
        
        await query.edit_message_text(f"✅ **{name}** shabloni muvaffaqiyatli o'chirildi.", parse_mode="Markdown")
    else:
        await query.edit_message_text("❌ Shablon topilmadi yoki allaqachon o'chirilgan.")

# --- ADD TEMPLATE CONVERSATION FLOW ---

async def start_add_template(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the add template flow."""
    user = update.effective_user
    if not is_admin(user.id):
        return

    # Temporary cancel keyboard
    keyboard = [["❌ Bekor qilish"]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

    await update.message.reply_text(
        "➕ **Yangi shablon qo'shish jarayoni boshlandi.**\n\n"
        "Shablon uchun qisqa va tushunarli nom kiriting (masalan: `Darslik`, `E'lon`):",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )
    return ADD_TEMPLATE_NAME

async def save_template_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Save the name and ask for content."""
    user = update.effective_user
    name = update.message.text.strip()

    if name == "❌ Bekor qilish":
        return await cancel_add_template(update, context)

    # Check if template name already exists
    existing = db_session.query(Template).filter(Template.name == name).first()
    if existing:
        await update.message.reply_text(
            f"❌ `{name}` nomli shablon allaqachon mavjud. Boshqa nom kiriting:",
            parse_mode="Markdown"
        )
        return ADD_TEMPLATE_NAME

    context.user_data['new_tpl_name'] = name
    
    await update.message.reply_text(
        f"👍 Shablon nomi: `{name}`\n\n"
        f"Endi shablon matnini kiriting.\n"
        f"Matnda dinamik qiymatlar uchun maxsus o'zgaruvchilarni `{'{VAR_NAME}'}` shaklida ishlating.\n"
        f"Masalan:\n`Bugun {'{TEACHER}'} tomonidan {'{SUBJECT}'} fani o'tildi.`\n\n"
        f"Eslatma: `{'{DATE}'}` o'zgaruvchisi tizim tomonidan avtomatik to'ldiriladi.",
        parse_mode="Markdown"
    )
    return ADD_TEMPLATE_CONTENT

async def save_template_content(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Save the content to DB and finish."""
    content = update.message.text.strip()
    
    if content == "❌ Bekor qilish":
        return await cancel_add_template(update, context)

    name = context.user_data['new_tpl_name']
    
    # Save template to DB
    new_template = Template(name=name, content=content)
    db_session.add(new_template)
    
    # Log action
    user = update.effective_user
    log = AuditLog(user_id=user.id, action="CREATE_TEMPLATE", details=f"Created template: {name}")
    db_session.add(log)
    
    db_session.commit()
    
    # Restore main menu keyboard
    keyboard = [
        ["🚀 Yangi Post"],
        ["📝 Shablonlar", "📜 Jurnallar"],
        ["ℹ️ Tizim Holati"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

    await update.message.reply_text(
        f"✅ Yangi shablon muvaffaqiyatli saqlandi!\n\n"
        f"📌 **Nomi:** {name}\n"
        f"📄 **Matni:**\n`{content}`",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )
    
    # Clear user data
    context.user_data.pop('new_tpl_name', None)
    return ConversationHandler.END

async def cancel_add_template(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancel the template creation flow."""
    # Restore main menu keyboard
    keyboard = [
        ["🚀 Yangi Post"],
        ["📝 Shablonlar", "📜 Jurnallar"],
        ["ℹ️ Tizim Holati"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    await update.message.reply_text(
        "❌ Shablon yaratish bekor qilindi.",
        reply_markup=reply_markup
    )
    context.user_data.pop('new_tpl_name', None)
    return ConversationHandler.END

def get_template_handlers():
    """Return handlers for template management."""
    # Conversation handler for adding templates
    add_template_conv = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex("^➕ Yangi Shablon Qo'shish$"), start_add_template)
        ],
        states={
            ADD_TEMPLATE_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_template_name)
            ],
            ADD_TEMPLATE_CONTENT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_template_content)
            ]
        },
        fallbacks=[
            MessageHandler(filters.Regex("^❌ Bekor qilish$"), cancel_add_template),
            CommandHandler("cancel", cancel_add_template)
        ]
    )

    return [
        MessageHandler(filters.Regex("^📝 Shablonlar$"), list_templates),
        CallbackQueryHandler(delete_template_callback, pattern=r"^del_tpl_\d+$"),
        add_template_conv
    ]
