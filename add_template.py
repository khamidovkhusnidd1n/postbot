from bot.database import db_session
from bot.models import Template

content = """🎨 O‘quv mashg‘ulotlari davom etmoqda!

O‘zbekiston Badiiy Akademiyasi huzuridagi Badiiy ta’lim yo‘nalishlarida pedagog va mutaxassis kadrlarni qayta tayyorlash hamda ularning malakasini oshirish markazida “Malaka oshirish” kurslariga jalb etilgan "{GURUH}" guruhi tinglovchilarining navbatdagi o‘quv mashg‘ulotlari davom etmoqda.

📚 Fan: "{FAN}"
🎓 Mashg‘ulotni olib boruvchi: {OQITUVCHI}

📢 O‘zBA huzuridagi Markaz Axborot xizmati

♻️ Bizni ijtimoiy tarmoqlarda kuzatib boring!
🔰 [Telegram](https://t.me/OzbahuzuridagiMarkaz) | 🔰 [Instagram](https://www.instagram.com/uzba.huzuridagi.markaz/) | 🔰 [Facebook](https://www.facebook.com/profile.php?id=61553898602399) | 🔰 [YouTube](https://www.youtube.com/channel/UC3GlQle7FAOwZjkd9WfGD3g) | 🔰 [Twitter](https://twitter.com/uzbamarkaz/likes) | 🔰 [Sayt](https://uzbamalaka.uz/)"""

def run():
    existing = db_session.query(Template).filter(Template.name == "Malaka Oshirish").first()
    if existing:
        existing.content = content
    else:
        t = Template(name='Malaka Oshirish', content=content)
        db_session.add(t)
    db_session.commit()
    print('Template added successfully!')

if __name__ == '__main__':
    run()
