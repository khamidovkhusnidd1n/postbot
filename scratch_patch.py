import os
import re

with open("bot/handlers/generator.py", "r", encoding="utf-8") as f:
    code = f.read()

# 1. Add google.generativeai import and config
imports = """
import google.generativeai as genai
from bot.config import GEMINI_API_KEY
from telegram import InputMediaPhoto

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
"""
code = code.replace("from bot.utils import get_template_variables, format_caption", "from bot.utils import get_template_variables, format_caption" + imports)


# 2. Add AI generation function at the top level
ai_funcs = """
async def generate_ai_caption(template_content, filled_vars):
    base_caption = format_caption(template_content, filled_vars)
    if not GEMINI_API_KEY:
        return base_caption
    
    prompt = (
        "Siz O'zbekiston Badiiy Akademiyasi huzuridagi markazning SMM mutaxassisisiz.\\n"
        "Quyidagi shablon va ma'lumotlar asosida post matnini yozishingiz kerak.\\n"
        "Shablondagi strukturani, belgilarni (emojilarni) va ijtimoiy tarmoq havolalarini umuman o'zgartirmang, "
        "lekin o'quv mashg'ulotlari haqida biroz qiziqarli (1-2 gap) qo'shimcha qiling, shablondan tashqariga chiqmang.\\n\\n"
        "Shablon + Ma'lumotlar:\\n"
        f"{base_caption}"
    )
    
    try:
        model = genai.GenerativeModel('gemini-1.5-flash')
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Gemini error: {e}")
        return base_caption

async def photos_done_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == "gen_cancel":
        from .generator import cancel_generator_inline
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
        from .generator import cancel_generator_inline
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
"""

code = code.replace("async def fill_variable", ai_funcs + "\nasync def fill_variable")

# 3. Modify WAITING_PHOTO handler
old_photo_received = """async def photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    \"\"\"Receive photo, download it, and generate preview.\"\"\"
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
    return PREVIEW_POST"""

new_photo_received = """async def photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    \"\"\"Receive photos (up to 6) and wait for user to click Done.\"\"\"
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
            f"✅ 1-rasm qabul qilindi. Yana rasmlar yuborishingiz mumkin (6 tagacha).\\n"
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
                    text=f"✅ {count}-rasm qabul qilindi. Yana yuborishingiz mumkin.\\nBarcha rasmlarni yuborib bo'lgach, quyidagi tugmani bosing:",
                    reply_markup=reply_markup
                )
            except Exception:
                pass

    return WAITING_PHOTO"""

code = code.replace(old_photo_received, new_photo_received)

# 4. Modify preview_send
old_send = """        try:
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
                )"""

new_send = """        try:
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
                await context.bot.send_media_group(chat_id=user.id, media=media)"""

code = code.replace(old_send, new_send)
code = code.replace("photo_path = context.user_data['photo_path']", "photo_paths = context.user_data.get('photo_paths', [])\n        photo_path = photo_paths[0] if photo_paths else ''")


# 5. Replace WAITING_PHOTO state handlers
old_states_waiting = """WAITING_PHOTO: [
                MessageHandler(filters.PHOTO, photo_received)
            ],"""
new_states_waiting = """WAITING_PHOTO: [
                MessageHandler(filters.PHOTO, photo_received),
                CallbackQueryHandler(photos_done_callback, pattern=r"^gen_photos_done|gen_cancel$")
            ],"""
code = code.replace(old_states_waiting, new_states_waiting)


# 6. Replace the text "Endi dars rasmini (photo) yuboring"
code = code.replace("Endi dars rasmini (photo) yuboring", "Endi dars rasmini yuboring (5-6 tagacha qabul qilinadi)")


# 7. Update edit_caption_received for multiple photos
old_edit = """    try:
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
        await update.message.reply_text(f"Rasm yo'qoldi yoki yuklanmadi. Matn:\\n\\n{new_caption}", reply_markup=reply_markup)"""

new_edit = """    try:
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
        await update.message.reply_text(f"Rasm yuklanmadi: {e}. Matn:\\n\\n{new_caption}", reply_markup=reply_markup)"""

code = code.replace(old_edit, new_edit)
code = code.replace("photo_path = context.user_data['photo_path']", "photo_paths = context.user_data.get('photo_paths', [])")

with open("bot/handlers/generator.py", "w", encoding="utf-8") as f:
    f.write(code)

print("Patch applied successfully.")
