import os
import re

with open('bot/handlers/generator.py', 'r', encoding='utf-8') as f:
    code = f.read()

# 1. Update template_selected_callback
old_template_selected = '''    # Start asking for variables
    context.user_data['variables_to_fill'] = vars_list
    context.user_data['filled_variables'] = {}
    context.user_data['current_variable_index'] = 0

    var_name = vars_list[0]
    await query.message.reply_text(f"📝 Iltimos, **{var_name}** uchun ma'lumot kiriting:", parse_mode="Markdown")
    return FILL_VARIABLES'''
new_template_selected = '''    context.user_data['variables_to_fill'] = vars_list
    
    await query.message.reply_text(
        "📝 **Ma'lumotlarni erkin shaklda yuboring:**\\n\\n"
        "AI shablondagi quyidagi ma'lumotlarni o'zi ajratib oladi:\\n"
        f"{', '.join(vars_list)}\\n\\n"
        "Misol uchun: _'Ertaga soat 10 da rangtasvir guruhiga Alisherov rasm chizishni o\\'rgatadi'_\\n\\n"
        "Barcha ma'lumotlarni bitta xabarda yozib yuboring.",
        parse_mode="Markdown"
    )
    return WAITING_INFO'''
code = code.replace(old_template_selected, new_template_selected)

# 2. Add WAITING_INFO state
if 'WAITING_INFO = 15' not in code:
    code = code.replace('FILL_VARIABLES = 2', 'FILL_VARIABLES = 2\\nWAITING_INFO = 15')

# 3. Replace fill_variable function with info_received function
old_fill_variable = '''async def fill_variable(update: Update, context: ContextTypes.DEFAULT_TYPE):'''
new_fill_variable = '''async def info_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    template_content = context.user_data['template_content']
    
    await update.message.reply_text("⏳ AI ma'lumotlarni tahlil qilib, postni tayyorlamoqda...")
    
    prompt = (
        "Siz O'zbekiston Badiiy Akademiyasi SMM mutaxassisisiz.\\n"
        "Foydalanuvchi oddiy tilda ma'lumot yubordi. Siz ushbu ma'lumotdan foydalanib, berilgan SHABLONNI to'ldirishingiz kerak.\\n\\n"
        "QOIDALAR:\\n"
        "1. Shablondagi barcha {qavs} ichidagi so'zlarni foydalanuvchi matniga moslab almashtiring.\\n"
        "2. Shablondagi tuzilishni, emojilarni va havolalarni MUTLAQO O'ZGARTIRMANG.\\n"
        "3. Agar shablonda 'Fan' degan qator bo'lsa (yoki foydalanuvchi qaysi fan/mavzu ekanini yozgan bo'lsa), mashg'ulot davomida nimalar o'rganilayotgani haqida qiziqarli 1-2 ta gap qo'shing. Bu gapni shablondagi 'O\\'zBA huzuridagi Markaz Axborot xizmati' qatoridan yuqoriga joylashtiring.\\n\\n"
        f"SHABLON:\\n{template_content}\\n\\n"
        f"FOYDALANUVCHI MA'LUMOTI:\\n{user_text}\\n\\n"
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
        "✅ Matn tayyor! Endi post uchun 1 tadan 6 tagacha rasm yuboring.\\n"
        "Barcha rasmlarni yuborib bo'lgach, pastdagi 'Tayyor' tugmasini bosing.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ Tayyor", callback_data="gen_photos_done"), InlineKeyboardButton("❌ Bekor qilish", callback_data="gen_cancel")]])
    )
    return WAITING_PHOTO

async def fill_variable(update: Update, context: ContextTypes.DEFAULT_TYPE):'''
code = code.replace(old_fill_variable, new_fill_variable)

# 4. Modify photos_done_callback
old_photos_done = '''    # Call Gemini to add the 1-2 sentences
    template_content = context.user_data['template_content']
    filled_vars = context.user_data.get('filled_variables', {})
    
    caption = await generate_ai_caption(template_content, filled_vars)
    context.user_data['final_caption'] = caption'''
new_photos_done = '''    # Caption is already generated in info_received!
    caption = context.user_data.get('final_caption', '')'''
code = re.sub(r'    # Call Gemini to add the 1-2 sentences.*?context\.user_data\[\'final_caption\'\] = caption', new_photos_done, code, flags=re.DOTALL)

# 5. Update ConversationHandler entry in get_generator_handlers
old_states_fill = '''FILL_VARIABLES: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, fill_variable)
            ],'''
new_states_fill = '''FILL_VARIABLES: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, fill_variable)
            ],
            WAITING_INFO: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, info_received)
            ],'''
code = code.replace(old_states_fill, new_states_fill)

with open('bot/handlers/generator.py', 'w', encoding='utf-8') as f:
    f.write(code)
print("done")
