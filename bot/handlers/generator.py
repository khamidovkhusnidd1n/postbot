import os
import re
from datetime import datetime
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
from bot.models import Template, Post, AuditLog
from bot.utils import get_template_variables, format_caption

# Conversation states
SELECT_TEMPLATE, FILL_VARIABLES, WAITING_PHOTO, PREVIEW_POST, EDITING_CAPTION = range(5)

async def start_generator(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the post generation flow by listing available templates."""
    user = update.effective_user
    if not is_admin(user.id):
        return

    templates = db_session.query(Template).all()
    if not templates:
        await update.message.reply_text(
            "❌ Tizimda hali hech qanday shablon yaratilmagan. Avval shablon yarating."
        )
        return ConversationHandler.END

    # Show inline keyboard to select template
    keyboard = []
    for temp in templates:
        keyboard.append([InlineKeyboardButton(temp.name, callback_data=f"gen_tpl_{temp.id}")])
    
    # Add cancel button
    keyboard.append([InlineKeyboardButton("❌ Bekor qilish", callback_data="gen_cancel")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # Show status with cancel reply keyboard just in case they want to type cancel
    cancel_keyboard = [["❌ Bekor qilish"]]
    reply_markup_text = ReplyKeyboardMarkup(cancel_keyboard, resize_keyboard=True)
    
    await update.message.reply_text(
        "🚀 **Yangi post yaratish jarayoni boshlandi.**\n\n"
        "Matn uchun shablonni tanlang:",
        reply_markup=reply_markup_text,
        parse_mode="Markdown"
    )
    
    # Save a temporary prompt message ID so we can edit it or clean it up
    msg = await update.message.reply_text(
        "Quyidagi shablonlardan birini tanlang:",
        reply_markup=reply_markup
    )
    context.user_data['prompt_message_id'] = msg.message_id
    
    return SELECT_TEMPLATE

async def template_selected_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle template selection inline button."""
    query = update.callback_query
    user = query.from_user
    if not is_admin(user.id):
        await query.answer("Ruxsat berilmagan!", show_alert=True)
        return

    await query.answer()
    
    data = query.data
    if data == "gen_cancel":
        return await cancel_generator_inline(query, context)
        
    template_id = int(data.split("_")[2])
    template = db_session.query(Template).filter(Template.id == template_id).first()
    
    if not template:
        await query.edit_message_text("❌ Shablon topilmadi.")
        return ConversationHandler.END

    # Save template info in context
    context.user_data['template_id'] = template.id
    context.user_data['template_content'] = template.content
    context.user_data['filled_variables'] = {}
    
    # Extract variables
    variables = get_template_variables(template.content)
    # Remove 'DATE' if it is in variables, since we fill it automatically
    if 'DATE' in variables:
        variables.remove('DATE')
        
    context.user_data['variables_to_fill'] = variables
    context.user_data['current_variable_index'] = 0

    if not variables:
        # No variables to fill, go straight to photo
        await query.edit_message_text(
            f"ℹ️ Tanlangan shablon: `{template.name}`\n"
            "Ushbu shablonda o'zgaruvchilar yo'q. Endi dars rasmini (photo) yuboring:",
            parse_mode="Markdown"
        )
        return WAITING_PHOTO

    # Ask for first variable
    first_var = variables[0]
    await query.edit_message_text(
        f"ℹ️ Tanlangan shablon: `{template.name}`\n\n"
        f"Iltimos, **{first_var}** qiymatini kiriting:",
        parse_mode="Markdown"
    )
    return FILL_VARIABLES

async def fill_variable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive variable values step by step."""
    val = update.message.text.strip()
    
    if val == "❌ Bekor qilish":
        return await cancel_generator(update, context)

    variables = context.user_data['variables_to_fill']
    idx = context.user_data['current_variable_index']
    current_var = variables[idx]
    
    # Save filled value
    context.user_data['filled_variables'][current_var] = val
    
    # Move to next
    idx += 1
    context.user_data['current_variable_index'] = idx
    
    if idx < len(variables):
        next_var = variables[idx]
        await update.message.reply_text(
            f"Rahmat. Endi **{next_var}** qiymatini kiriting:",
            parse_mode="Markdown"
        )
        return FILL_VARIABLES
    else:
        await update.message.reply_text(
            "✅ Barcha o'zgaruvchilar to'ldirildi. Endi dars rasmini (photo) yuboring:"
        )
        return WAITING_PHOTO

async def photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive photo, download it, and generate preview."""
    # Ensure message contains photo
    if not update.message.photo:
        await update.message.reply_text("❌ Iltimos, faqat rasm yuboring (fayl ko'rinishida emas, rasm sifatida):")
        return WAITING_PHOTO

    # Download largest size of photo
    photo_file = await update.message.photo[-1].get_file()
    
    # Define folder structure: photos/YYYY-MM-DD/
    today_str = datetime.now().strftime('%Y-%m-%d')
    folder_path = os.path.join('photos', today_str)
    os.makedirs(folder_path, exist_ok=True)
    
    # File name based on timestamp
    file_name = f"{int(datetime.now().timestamp())}.jpg"
    local_path = os.path.join(folder_path, file_name)
    
    try:
        await photo_file.download_to_drive(local_path)
        context.user_data['photo_path'] = local_path
    except Exception as e:
        print(f"Error downloading photo: {e}")
        # Fallback to file_id if download fails
        context.user_data['photo_path'] = update.message.photo[-1].file_id

    # Generate formatted caption
    template_content = context.user_data['template_content']
    filled_vars = context.user_data['filled_variables']
    final_caption = format_caption(template_content, filled_vars)
    context.user_data['final_caption'] = final_caption

    # Preview message
    await update.message.reply_text("👀 **Post tayyor bo'ldi. Preview ko'rinishi:**", parse_mode="Markdown")
    
    # Inline buttons for posting
    inline_keyboard = [
        [InlineKeyboardButton("📥 Postni olish", callback_data="preview_send")],
        [InlineKeyboardButton("✍️ Matnni tahrirlash", callback_data="preview_edit")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="preview_cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(inline_keyboard)
    
    # Send preview (photo + caption)
    # Using local path if it is file_id or exists
    photo_source = local_path if os.path.exists(local_path) else update.message.photo[-1].file_id
    
    # Send the photo with caption
    try:
        with open(photo_source, 'rb') as photo:
            msg = await update.message.reply_photo(
                photo=photo,
                caption=final_caption,
                reply_markup=reply_markup,
                parse_mode="Markdown"
            )
    except Exception:
        # Fallback to file_id
        msg = await update.message.reply_photo(
            photo=update.message.photo[-1].file_id,
            caption=final_caption,
            reply_markup=reply_markup,
            parse_mode="Markdown"
        )
        
    context.user_data['preview_msg_id'] = msg.message_id
    return PREVIEW_POST

async def preview_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle actions from preview screen."""
    query = update.callback_query
    user = query.from_user
    if not is_admin(user.id):
        await query.answer("Ruxsat berilmagan!", show_alert=True)
        return

    await query.answer()
    data = query.data

    if data == "preview_cancel":
        return await cancel_generator_inline(query, context)

    elif data == "preview_edit":
        await query.message.reply_text(
            "✍️ Yangi to'liq tavsif matnini yuboring (barcha matnni qaytadan yozib yuborasiz):"
        )
        return EDITING_CAPTION

    elif data == "preview_send":
        # Send directly to the user!
        caption = context.user_data['final_caption']
        photo_path = context.user_data['photo_path']
        
        # Save placeholder record in DB
        db_post = Post(photo_path=photo_path, caption=caption, status='pending')
        db_session.add(db_post)
        db_session.commit()

        try:
            if os.path.exists(photo_path):
                with open(photo_path, 'rb') as photo:
                    await context.bot.send_photo(
                        chat_id=user.id,
                        photo=photo,
                        caption=caption,
                        parse_mode="Markdown"
                    )
            else:
                await context.bot.send_photo(
                    chat_id=user.id,
                    photo=photo_path,  # file_id
                    caption=caption,
                    parse_mode="Markdown"
                )
            
            # Update DB status
            db_post.status = 'sent'
            db_post.sent_at = datetime.utcnow()
            
            # Log audit
            log = AuditLog(user_id=user.id, action="POST_GENERATED", details=f"Post #{db_post.id} generated and sent to user.")
            db_session.add(log)
            db_session.commit()

            # Restore main menu keyboard
            keyboard = [
                ["🚀 Yangi Post"],
                ["📝 Shablonlar", "📜 Jurnallar"],
                ["ℹ️ Tizim Holati"]
            ]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

            # Edit message to remove inline buttons
            await query.edit_message_caption(caption=caption + "\n\n✅ **Post yuborildi!**", parse_mode="Markdown")
            await query.message.reply_text(
                "📥 Tayyor post sizga yuborildi. Uni nusxalab olishingiz yoki kanalingizga forward qilishingiz mumkin!", 
                reply_markup=reply_markup
            )
            
        except Exception as e:
            db_post.status = 'failed'
            db_post.error_message = str(e)
            db_session.commit()
            
            # Log error
            log = AuditLog(user_id=user.id, action="POST_FAILED", details=f"Post #{db_post.id} failed: {str(e)}")
            db_session.add(log)
            db_session.commit()
            
            await query.message.reply_text(f"❌ Postni yuborishda xatolik yuz berdi: {str(e)}")
            
        # Clean up
        clean_user_data(context)
        return ConversationHandler.END

async def edit_caption_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive custom edited caption and show preview again."""
    new_caption = update.message.text.strip()
    
    if new_caption == "❌ Bekor qilish":
        return await cancel_generator(update, context)

    context.user_data['final_caption'] = new_caption
    photo_path = context.user_data['photo_path']

    inline_keyboard = [
        [InlineKeyboardButton("📥 Postni olish", callback_data="preview_send")],
        [InlineKeyboardButton("✍️ Matnni tahrirlash", callback_data="preview_edit")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="preview_cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(inline_keyboard)

    await update.message.reply_text("👀 **Tahrirlangan post preview ko'rinishi:**", parse_mode="Markdown")

    try:
        if os.path.exists(photo_path):
            with open(photo_path, 'rb') as photo:
                msg = await update.message.reply_photo(
                    photo=photo,
                    caption=new_caption,
                    reply_markup=reply_markup,
                    parse_mode="Markdown"
                )
        else:
            msg = await update.message.reply_photo(
                photo=photo_path,
                caption=new_caption,
                reply_markup=reply_markup,
                parse_mode="Markdown"
            )
    except Exception:
        # Fallback to text only preview if photo error
        await update.message.reply_text(f"Rasm yo'qoldi yoki yuklanmadi. Matn:\n\n{new_caption}", reply_markup=reply_markup)
        
    return PREVIEW_POST

async def cancel_generator(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancel generator via text command."""
    keyboard = [
        ["🚀 Yangi Post"],
        ["📝 Shablonlar", "📜 Jurnallar"],
        ["ℹ️ Tizim Holati"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text("❌ Post yaratish jarayoni bekor qilindi.", reply_markup=reply_markup)
    clean_user_data(context)
    return ConversationHandler.END

async def cancel_generator_inline(query, context: ContextTypes.DEFAULT_TYPE):
    """Cancel generator via inline button."""
    keyboard = [
        ["🚀 Yangi Post"],
        ["📝 Shablonlar", "📜 Jurnallar"],
        ["ℹ️ Tizim Holati"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await query.message.reply_text("❌ Post yaratish jarayoni bekor qilindi.", reply_markup=reply_markup)
    try:
        await query.message.delete()
    except Exception:
        pass
    clean_user_data(context)
    return ConversationHandler.END

def clean_user_data(context: ContextTypes.DEFAULT_TYPE):
    """Clear all keys used during post generation."""
    keys = ['template_id', 'template_content', 'filled_variables', 'variables_to_fill', 
            'current_variable_index', 'photo_path', 'final_caption', 'prompt_message_id', 'preview_msg_id']
    for key in keys:
        context.user_data.pop(key, None)

def get_generator_handlers():
    """Return handlers for post generator flow."""
    conv = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex("^🚀 Yangi Post$"), start_generator)
        ],
        states={
            SELECT_TEMPLATE: [
                CallbackQueryHandler(template_selected_callback, pattern=r"^gen_tpl_\d+$"),
                CallbackQueryHandler(template_selected_callback, pattern="^gen_cancel$")
            ],
            FILL_VARIABLES: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, fill_variable)
            ],
            WAITING_PHOTO: [
                MessageHandler(filters.PHOTO, photo_received)
            ],
            PREVIEW_POST: [
                CallbackQueryHandler(preview_callback, pattern=r"^preview_(send|edit|cancel)$")
            ],
            EDITING_CAPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_caption_received)
            ]
        },
        fallbacks=[
            MessageHandler(filters.Regex("^❌ Bekor qilish$"), cancel_generator),
            CommandHandler("cancel", cancel_generator)
        ]
    )
    return [conv]
