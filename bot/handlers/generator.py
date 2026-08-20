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
import google.generativeai as genai
from bot.config import GEMINI_API_KEY
from telegram import InputMediaPhoto

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)


# Conversation states
SELECT_TEMPLATE, FILL_VARIABLES, WAITING_PHOTO, PREVIEW_POST, EDITING_CAPTION = range(5)

async def start_generator(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the post generation flow by listing available templates."""
    user = update.effective_user
    if not is_admin(user.id):
        return

    try:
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
    except Exception as e:
        await update.message.reply_text(f"❌ Xatolik yuz berdi: {str(e)}")
        return ConversationHandler.END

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
            "Ushbu shablonda o'zgaruvchilar yo'q. Endi dars rasmini yuboring (5-6 tagacha qabul qilinadi):",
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


async def generate_ai_caption(template_content, filled_vars):
    base_caption = format_caption(template_content, filled_vars)
    if not GEMINI_API_KEY:
        return base_caption
    
    prompt = (
        "Siz O'zbekiston Badiiy Akademiyasi huzuridagi markazning SMM mutaxassisisiz.\n"
        "Vazifangiz: Berilgan post matniga (shablon tuzilishini mutlaqo buzmagan holda) faqat 1-2 ta gap qo'shish.\n"
        "Qo'shiladigan gap shartlari:\n"
        "1. Postdagi 'Fan' nomidan kelib chiqib, ushbu mashg'ulot davomida nimalar o'rganilayotgani yoki qilinayotgani haqida qiziqarli ma'lumot yozing (Masalan: 'Mashg'ulot davomida ishtirokchilar ... qoidalarini amalda sinab ko'rishmoqda').\n"
        "2. Bu gapni 'Fan' va 'Mashg'ulotni olib boruvchi' qatorlaridan pastga, lekin 'O'zBA huzuridagi Markaz Axborot xizmati' qatoridan yuqoriga joylashtiring.\n"
        "3. Postdagi qolgan BARCHA matnlar, sarlavha, pastdagi ijtimoiy tarmoq havolalari, emojilar o'zgarishsiz, aslicha qolishi SHART.\n\n"
        f"Post matni:\n{base_caption}"
    )
    
    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Gemini error: {e}")
        return base_caption

async def photos_done_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == "gen_cancel":
        return await cancel_generator_inline(query, context)
        
    await query.edit_message_text("⏳ AI matnni shakllantirmoqda, kuting...")
    
    template_content = context.user_data['template_content']
    filled_vars = context.user_data['filled_variables']
    
    final_caption = await generate_ai_caption(template_content, filled_vars)
    context.user_data['final_caption'] = final_caption

    await query.message.reply_text("👀 **Post tayyor bo'ldi. Preview ko'rinishi:**", parse_mode="Markdown")
    
    inline_keyboard = [
        [InlineKeyboardButton("📥 Postni olish", callback_data="preview_send")],
        [InlineKeyboardButton("✍️ Matnni tahrirlash", callback_data="preview_edit")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="preview_cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(inline_keyboard)
    
    photo_paths = context.user_data.get('photo_paths', [])
    
    if not photo_paths:
        await query.message.reply_text("❌ Rasm topilmadi. Bekor qilinmoqda.")
        return await cancel_generator_inline(query, context)

    # Preview with multiple photos if possible
    try:
        if len(photo_paths) == 1:
            photo_source = photo_paths[0] if os.path.exists(photo_paths[0]) else photo_paths[0]
            with open(photo_source, 'rb') if os.path.exists(photo_source) else photo_source as p:
                msg = await context.bot.send_photo(
                    chat_id=query.message.chat_id,
                    photo=p if os.path.exists(photo_source) else photo_source,
                    caption=final_caption,
                    reply_markup=reply_markup,
                    parse_mode="Markdown"
                )
            context.user_data['preview_msg_id'] = msg.message_id
        else:
            media = []
            for i, p in enumerate(photo_paths):
                m_photo = open(p, 'rb') if os.path.exists(p) else p
                if i == 0:
                    media.append(InputMediaPhoto(media=m_photo, caption=final_caption, parse_mode="Markdown"))
                else:
                    media.append(InputMediaPhoto(media=m_photo))
            msgs = await context.bot.send_media_group(
                chat_id=query.message.chat_id,
                media=media
            )
            context.user_data['preview_msg_id'] = msgs[0].message_id
            btn_msg = await query.message.reply_text("Quyidagi harakatni tanlang:", reply_markup=reply_markup)
            context.user_data['preview_btn_msg_id'] = btn_msg.message_id
            
    except Exception as e:
        print(f"Error in preview: {e}")
        await query.message.reply_text(f"Xatolik: {e}")
        
    return PREVIEW_POST

async def info_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    template_content = context.user_data['template_content']
    
    await update.message.reply_text("⏳ AI ma'lumotlarni tahlil qilib, postni tayyorlamoqda...")
    
    prompt = (
        "Siz O'zbekiston Badiiy Akademiyasi SMM mutaxassisisiz.\n"
        "Foydalanuvchi oddiy tilda ma'lumot yubordi. Siz ushbu ma'lumotdan foydalanib, berilgan SHABLONNI to'ldirishingiz kerak.\n\n"
        "QOIDALAR:\n"
        "1. Shablondagi barcha {qavs} ichidagi so'zlarni foydalanuvchi matniga moslab almashtiring.\n"
        "2. Shablondagi tuzilishni, emojilarni va havolalarni MUTLAQO O'ZGARTIRMANG.\n"
        "3. Agar shablonda 'Fan' degan qator bo'lsa (yoki foydalanuvchi qaysi fan/mavzu ekanini yozgan bo'lsa), mashg'ulot davomida nimalar o'rganilayotgani haqida qiziqarli 1-2 ta gap qo'shing. Bu gapni shablondagi 'O\'zBA huzuridagi Markaz Axborot xizmati' qatoridan yuqoriga joylashtiring.\n\n"
        f"SHABLON:\n{template_content}\n\n"
        f"FOYDALANUVCHI MA'LUMOTI:\n{user_text}\n\n"
        "Tayyor postni yuboring (hech qanday qo'shimcha izohlarsiz):"
    )
    
    try:
        import google.generativeai as genai
        model = genai.GenerativeModel('gemini-2.5-flash')
        response = model.generate_content(prompt)
        final_text = response.text.strip()
    except Exception as e:
        await update.message.reply_text(f"❌ AI tahlilida xatolik: {e}")
        return ConversationHandler.END
        
    context.user_data['final_caption'] = final_text
    
    # Now ask for photos
    from telegram import InlineKeyboardMarkup, InlineKeyboardButton
    await update.message.reply_text(
        "✅ Matn tayyor! Endi post uchun 1 tadan 6 tagacha rasm yuboring.\n"
        "Barcha rasmlarni yuborib bo'lgach, pastdagi 'Tayyor' tugmasini bosing.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ Tayyor", callback_data="gen_photos_done"), InlineKeyboardButton("❌ Bekor qilish", callback_data="gen_cancel")]])
    )
    return WAITING_PHOTO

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
            "✅ Barcha o'zgaruvchilar to'ldirildi. Endi dars rasmini yuboring (5-6 tagacha qabul qilinadi):"
        )
        return WAITING_PHOTO

async def photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive photos (up to 6) and wait for user to click Done."""
    if not update.message.photo:
        await update.message.reply_text("❌ Iltimos, faqat rasm yuboring (fayl ko'rinishida emas, rasm sifatida):")
        return WAITING_PHOTO

    photo_file = await update.message.photo[-1].get_file()
    
    today_str = datetime.now().strftime('%Y-%m-%d')
    folder_path = os.path.join('photos', today_str)
    os.makedirs(folder_path, exist_ok=True)
    
    file_name = f"{int(datetime.now().timestamp())}_{update.message.message_id}.jpg"
    local_path = os.path.join(folder_path, file_name)
    
    if 'photo_paths' not in context.user_data:
        context.user_data['photo_paths'] = []

    try:
        await photo_file.download_to_drive(local_path)
        context.user_data['photo_paths'].append(local_path)
    except Exception as e:
        print(f"Error downloading photo: {e}")
        context.user_data['photo_paths'].append(update.message.photo[-1].file_id)

    count = len(context.user_data['photo_paths'])
    
    keyboard = [
        [InlineKeyboardButton("✅ Barcha rasmlarni yukladim (Tayyor)", callback_data="gen_photos_done")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="gen_cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if count == 1:
        msg = await update.message.reply_text(
            f"✅ 1-rasm qabul qilindi. Yana rasmlar yuborishingiz mumkin (6 tagacha).\n"
            f"Barcha rasmlarni yuborib bo'lgach, quyidagi tugmani bosing:",
            reply_markup=reply_markup
        )
        context.user_data['photo_prompt_msg_id'] = msg.message_id
    else:
        prompt_msg_id = context.user_data.get('photo_prompt_msg_id')
        if prompt_msg_id:
            try:
                await context.bot.edit_message_text(
                    chat_id=update.message.chat_id,
                    message_id=prompt_msg_id,
                    text=f"✅ {count}-rasm qabul qilindi. Yana yuborishingiz mumkin.\nBarcha rasmlarni yuborib bo'lgach, quyidagi tugmani bosing:",
                    reply_markup=reply_markup
                )
            except Exception:
                pass

    return WAITING_PHOTO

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
        photo_paths = context.user_data.get('photo_paths', [])
        photo_path = photo_paths[0] if photo_paths else ''
        
        # Save placeholder record in DB
        db_post = Post(photo_path=photo_path, caption=caption, status='pending')
        db_session.add(db_post)
        db_session.commit()

        try:
            photo_paths = context.user_data.get('photo_paths', [])
            if len(photo_paths) == 1:
                p = photo_paths[0]
                await context.bot.send_photo(
                    chat_id=user.id,
                    photo=open(p, 'rb') if os.path.exists(p) else p,
                    caption=caption,
                    parse_mode="Markdown"
                )
            else:
                media = []
                for i, p in enumerate(photo_paths):
                    if i == 0:
                        media.append(InputMediaPhoto(media=open(p, 'rb') if os.path.exists(p) else p, caption=caption, parse_mode="Markdown"))
                    else:
                        media.append(InputMediaPhoto(media=open(p, 'rb') if os.path.exists(p) else p))
                await context.bot.send_media_group(chat_id=user.id, media=media)
            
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
    photo_paths = context.user_data.get('photo_paths', [])
    photo_path = photo_paths[0] if photo_paths else ''

    inline_keyboard = [
        [InlineKeyboardButton("📥 Postni olish", callback_data="preview_send")],
        [InlineKeyboardButton("✍️ Matnni tahrirlash", callback_data="preview_edit")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="preview_cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(inline_keyboard)

    await update.message.reply_text("👀 **Tahrirlangan post preview ko'rinishi:**", parse_mode="Markdown")

    try:
        photo_paths = context.user_data.get('photo_paths', [])
        if len(photo_paths) == 1:
            p = photo_paths[0]
            msg = await update.message.reply_photo(
                photo=open(p, 'rb') if os.path.exists(p) else p,
                caption=new_caption,
                reply_markup=reply_markup,
                parse_mode="Markdown"
            )
        else:
            media = []
            for i, p in enumerate(photo_paths):
                if i == 0:
                    media.append(InputMediaPhoto(media=open(p, 'rb') if os.path.exists(p) else p, caption=new_caption, parse_mode="Markdown"))
                else:
                    media.append(InputMediaPhoto(media=open(p, 'rb') if os.path.exists(p) else p))
            msgs = await context.bot.send_media_group(chat_id=update.message.chat_id, media=media)
            await update.message.reply_text("Quyidagi harakatni tanlang:", reply_markup=reply_markup)
    except Exception as e:
        await update.message.reply_text(f"Rasm yuklanmadi: {e}. Matn:\n\n{new_caption}", reply_markup=reply_markup)
        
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
            WAITING_INFO: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, info_received)
            ],
            WAITING_PHOTO: [
                MessageHandler(filters.PHOTO, photo_received),
                CallbackQueryHandler(photos_done_callback, pattern=r"^gen_photos_done|gen_cancel$")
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
