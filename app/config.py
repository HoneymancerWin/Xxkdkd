import os
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

DATA = BASE / "data"
DATA.mkdir(exist_ok=True)

# Один или несколько ботов через запятую: у всех общий каталог и общие заказы, работают независимо
BOT_TOKENS = [t.strip() for t in (os.environ.get("BOT_TOKENS") or os.environ.get("BOT_TOKEN", "")).split(",") if t.strip()]
if not BOT_TOKENS:
    raise SystemExit("В .env не заполнен BOT_TOKENS")
ADMIN_IDS = {int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",") if x}
