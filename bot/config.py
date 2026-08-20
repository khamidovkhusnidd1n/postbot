import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Bot Token
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN == "your_bot_token_here":
    print("WARNING: TELEGRAM_BOT_TOKEN is not set or using placeholder!")



# Database URL
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///bot.db")

# Admin IDs (List of integers)
admin_ids_raw = os.getenv("ADMIN_IDS", "")
ADMIN_IDS = []
if admin_ids_raw:
    try:
        ADMIN_IDS = [int(x.strip()) for x in admin_ids_raw.split(",") if x.strip()]
    except ValueError:
        print("ERROR: ADMIN_IDS in .env must be comma-separated integers.")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

def is_admin(user_id: int) -> bool:
    """Check if a user is an administrator."""
    return user_id in ADMIN_IDS
