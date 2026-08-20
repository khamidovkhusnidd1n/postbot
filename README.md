# O'zBA Telegram Bot Post Generator

Ushbu bot O'zBA Huzuridagi Mark uchun dars rasmlari va tavsiflarini (caption) shablonlar asosida tezkor generatsiya qilish va tayyor post ko'rinishida olish uchun yaratilgan professional tizimdir.

---

## 🛠 Texnologiyalar
* **Python** 3.10+
* **python-telegram-bot** v20+ (Asinxron kutubxona)
* **SQLAlchemy** (Ma'lumotlar bazasi ORM)
* **SQLite** (Lokal ma'lumotlar bazasi - qo'shimcha server talab qilmaydi)

---

## 🚀 O'rnatish va Ishga tushirish

### 1. Python va Kutubxonalarni o'rnatish
Loyiha joylashgan papkada virtual muhit yaratib, kutubxonalarni o'rnating:

```bash
# Virtual muhit yaratish
python -m venv venv

# Virtual muhitni faollashtirish (Windows)
venv\Scripts\activate

# Kutubxonalarni o'rnatish
pip install -r requirements.txt
```

### 2. Sozlamalar (`.env` fayli)
`.env` faylini matn muharriri orqali oching va o'z sozlamalaringizni kiriting:

```env
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwxyZ  # @BotFather bergan token
ADMIN_IDS=987654321,123456789                          # Botdan foydalana oladigan adminlar ID ro'yxati
DATABASE_URL=sqlite:///bot.db                          # SQLite bazasi fayli
```

> 💡 **Eslatma:** Telegram ID raqamingizni aniqlash uchun Telegramda [@userinfobot](https://t.me/userinfobot) botidan foydalanishingiz mumkin.

### 3. Botni Ishga Tushirish
Barcha sozlamalar bajarilgandan so'ng botni ishga tushiring:

```bash
python run.py
```
Tizim avtomatik ravishda SQLite bazasini va kerakli jadvallarni (`bot.db` faylini) yaratadi.

---

## 📂 Loyiha Tuzilishi

* `run.py` - Botni ishga tushiruvchi asosiy kirish nuqtasi.
* `bot/config.py` - `.env` sozlamalarini o'qish va xavfsizlik (is_admin) tekshiruvi.
* `bot/database.py` - Ma'lumotlar bazasiga ulanish.
* `bot/models.py` - Ma'lumotlar bazasi jadvallari (Templates, Posts, Logs).
* `bot/utils.py` - Matnni formatlash va o'zgaruvchilarni ajratib olish funksiyalari.
* `bot/handlers/` - Botning muloqot va buyruqlar logikasi:
  * `start.py` - Botga kirish va menyular.
  * `generator.py` - Post yaratish va kanalga yuborish muloqoti.
  * `template.py` - Shablonlarni qo'shish va o'chirish.

---

## 📝 Foydalanish Qo'llanmasi

1. **Botni ishga tushirish:** Botga `/start` buyrug'ini yuboring. Agar sizning ID raqamingiz `.env` faylidagi `ADMIN_IDS` ro'yxatida bo'lsa, sizga boshqaruv paneli menyusi ochiladi.
2. **Shablon Yaratish:**
   * **📝 Shablonlar** -> **➕ Yangi Shablon Qo'shish** tugmalarini bosing.
   * Shablonga nom bering (masalan: `Biologiya`).
   * Shablon matnini kiriting. Dinamik o'zgaruvchilar uchun `{O'zgaruvchi_Nomi}` shaklida ishlating. Masalan:
     ```text
     📚 BIOLOGIYA DARSI 📚
     👨‍🏫 O'qituvchi: {TEACHER}
     📝 Mavzu: {TOPIC}
     
     🌟 Bugungi darsda faol qatnashgan o'quvchilar: {STUDENTS}
     ```
3. **Post Yaratish:**
   * **🚀 Yangi Post** tugmasini bosing.
   * Bot sizga mavjud shablonlar ro'yxatini ko'rsatadi, keragini tanlang.
   * Bot sizdan navbatma-navbat shablondagi o'zgaruvchilarni kiritishingizni so'raydi (masalan: avval `TEACHER`, keyin `TOPIC`, so'ng `STUDENTS`).
   * Bot dars rasmini yuklashingizni so'raydi.
   * Rasm yuborilgach, bot tayyor postning **Preview** ko'rinishini chiqaradi.
   * **📥 Postni olish** tugmasini bossangiz, tayyor post sizga yuboriladi, uni nusxalab olishingiz yoki kanalingizga forward qilishingiz mumkin. **✍️ Matnni tahrirlash** orqali esa matnni olishdan oldin qo'shimcha o'zgartirishingiz mumkin.
