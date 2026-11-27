"""База: дерево меню (кнопки, тексты, фото, тарифы), настройки, пользователи, заказы.

Все подписи и тексты хранятся по языкам: {"ru": "...", "en": "..."}. Если перевода нет — берётся русский.
"""
import json
import sqlite3
import time

from .config import DATA

conn = sqlite3.connect(DATA / "shop.db", isolation_level=None)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA journal_mode=WAL")

LANGS = ("ru", "en")

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, parent_id INTEGER, sort INTEGER DEFAULT 0,
  kind TEXT DEFAULT 'menu', label TEXT DEFAULT '{}', text TEXT DEFAULT '{}', photo TEXT DEFAULT '',
  url TEXT DEFAULT '', price TEXT DEFAULT '', cols INTEGER DEFAULT 2);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, lang TEXT DEFAULT 'ru', created_at INTEGER);
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, node_id INTEGER, title TEXT, price TEXT,
  status TEXT DEFAULT 'new', created_at INTEGER, bot TEXT DEFAULT '');
"""

# Тексты и подписи вне каталога. Меняются в боте: /admin → «Кнопки и тексты»
DEFAULT_SETTINGS = {
    "btn_catalog": {"ru": "🛍 Каталог", "en": "🛍 Catalog"},
    "btn_orders": {"ru": "📦 Мои заказы", "en": "📦 My orders"},
    "btn_profile": {"ru": "👤 Профиль", "en": "👤 Profile"},
    "btn_manager": {"ru": "💬 Помощь менеджера", "en": "💬 Manager help"},
    "btn_back": {"ru": "« Назад", "en": "« Back"},
    "btn_buy": {"ru": "🛒 Купить", "en": "🛒 Buy"},
    "welcome": {"ru": "Привет! 👋\nЗдесь можно купить подписки и аккаунты нейросетей.\n\nОткройте каталог кнопкой внизу.",
                "en": "Hi! 👋\nHere you can buy AI subscriptions and accounts.\n\nOpen the catalog with the button below."},
    "manager_text": {"ru": "Напишите нашему менеджеру — он ответит на любые вопросы 👇",
                     "en": "Message our manager — they will answer any questions 👇"},
    "manager_username": {"ru": ""},
    "buy_text": {"ru": "✅ Заказ #{order} оформлен!\nМенеджер скоро свяжется с вами, или напишите ему сами 👇",
                 "en": "✅ Order #{order} placed!\nThe manager will contact you soon, or message them yourself 👇"},
    "orders_empty": {"ru": "У вас пока нет заказов.", "en": "You have no orders yet."},
    "lang_choose": {"ru": "Выберите язык:", "en": "Choose your language:"},
    "all_text": {"ru": "Все товары:", "en": "All products:"},
}


def q(sql: str, *args) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def q1(sql: str, *args) -> dict | None:
    row = conn.execute(sql, args).fetchone()
    return dict(row) if row else None


def ex(sql: str, *args) -> sqlite3.Cursor:
    return conn.execute(sql, args)


def tr(value: str | dict | None, lang: str) -> str:
    """Текст на нужном языке, иначе русский."""
    d = value if isinstance(value, dict) else json.loads(value or "{}")
    return d.get(lang) or d.get("ru") or ""


def with_lang(value: str | None, lang: str, text: str) -> str:
    d = json.loads(value or "{}")
    d[lang] = text
    return json.dumps(d, ensure_ascii=False)


# ---------- настройки ----------

def setting(key: str, lang: str = "ru") -> str:
    row = q1("SELECT value FROM settings WHERE key=?", key)
    return tr(row["value"] if row else DEFAULT_SETTINGS.get(key, {}), lang)


def set_setting(key: str, lang: str, text: str) -> None:
    row = q1("SELECT value FROM settings WHERE key=?", key)
    ex("INSERT OR REPLACE INTO settings VALUES (?, ?)", key, with_lang(row["value"] if row else "{}", lang, text))


def setting_variants(key: str) -> set[str]:
    """Все языковые варианты подписи — чтобы узнать нажатую кнопку нижнего меню."""
    row = q1("SELECT value FROM settings WHERE key=?", key)
    return {v for v in json.loads(row["value"] if row else "{}").values() if v}


# ---------- меню ----------

def node(node_id: int) -> dict | None:
    return q1("SELECT * FROM nodes WHERE id=?", node_id)


def root() -> dict:
    return q1("SELECT * FROM nodes WHERE parent_id IS NULL ORDER BY id LIMIT 1")


def children(node_id: int) -> list[dict]:
    return q("SELECT * FROM nodes WHERE parent_id=? ORDER BY sort, id", node_id)


def add_node(parent_id: int | None, kind: str, label: dict, text: dict | None = None, **extra) -> int:
    sort = q1("SELECT COALESCE(MAX(sort), 0) + 1 AS s FROM nodes WHERE parent_id IS ?", parent_id)["s"]
    cols = extra.pop("cols", 2)
    return ex("INSERT INTO nodes(parent_id, sort, kind, label, text, price, url, cols) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
              parent_id, sort, kind, json.dumps(label, ensure_ascii=False),
              json.dumps(text or {}, ensure_ascii=False), extra.get("price", ""), extra.get("url", ""), cols).lastrowid


def delete_node(node_id: int) -> None:
    for child in children(node_id):
        delete_node(child["id"])
    ex("DELETE FROM nodes WHERE id=?", node_id)


def move_up(node_id: int) -> None:
    n = node(node_id)
    siblings = children(n["parent_id"])
    i = next(i for i, s in enumerate(siblings) if s["id"] == node_id)
    if i == 0:
        return
    for pos, s in enumerate(siblings):
        ex("UPDATE nodes SET sort=? WHERE id=?", pos, s["id"])
    ex("UPDATE nodes SET sort=? WHERE id=?", i - 1, node_id)
    ex("UPDATE nodes SET sort=? WHERE id=?", i, siblings[i - 1]["id"])


def all_tariffs() -> list[dict]:
    return q("SELECT * FROM nodes WHERE kind='tariff' ORDER BY parent_id, sort, id")


def seed() -> None:
    """Стартовое меню. Дальше всё меняется в боте через /admin."""
    cat = add_node(None, "menu", {"ru": "Каталог", "en": "Catalog"},
                   {"ru": "🛍 <b>Каталог</b>\n\nПодписки и аккаунты нейросетей. Выберите сервис 👇",
                    "en": "🛍 <b>Catalog</b>\n\nAI subscriptions and accounts. Choose a service 👇"})
    claude = add_node(cat, "menu", {"ru": "Claude", "en": "Claude"},
                      {"ru": "<b>Claude</b>\n\nВыберите категорию 👇", "en": "<b>Claude</b>\n\nChoose a category 👇"})
    ready = add_node(claude, "menu", {"ru": "Готовые аккаунты", "en": "Ready accounts"},
                     {"ru": "<b>Готовые аккаунты Claude</b>\n\nВыберите тариф 👇",
                      "en": "<b>Ready Claude accounts</b>\n\nChoose a plan 👇"}, cols=1)
    add_node(ready, "tariff", {"ru": "Тариф 1", "en": "Plan 1"},
             {"ru": "<b>Тариф 1</b>\n\nОписание тарифа.", "en": "<b>Plan 1</b>\n\nPlan description."}, price="1000 ₽")
    add_node(ready, "tariff", {"ru": "Тариф 2", "en": "Plan 2"},
             {"ru": "<b>Тариф 2</b>\n\nОписание тарифа.", "en": "<b>Plan 2</b>\n\nPlan description."}, price="2000 ₽")
    for ru, en in (("Настройка аккаунта", "Account setup"), ("Обучение", "Training"), ("Подписки", "Subscriptions")):
        add_node(claude, "menu", {"ru": ru, "en": en}, {"ru": f"<b>{ru}</b>\n\nРаздел скоро будет заполнен.",
                                                        "en": f"<b>{en}</b>\n\nComing soon."})
    more = add_node(claude, "menu", {"ru": "Далее ➡️", "en": "Next ➡️"},
                    {"ru": "<b>Claude</b>\n\nДругие категории 👇", "en": "<b>Claude</b>\n\nMore categories 👇"})
    add_node(more, "menu", {"ru": "Услуги", "en": "Services"},
             {"ru": "<b>Услуги</b>\n\nРаздел скоро будет заполнен.", "en": "<b>Services</b>\n\nComing soon."})
    add_node(cat, "menu", {"ru": "Codex", "en": "Codex"},
             {"ru": "<b>Codex</b>\n\nРаздел скоро будет заполнен.", "en": "<b>Codex</b>\n\nComing soon."})
    add_node(cat, "all", {"ru": "📋 Весь каталог", "en": "📋 Full catalog"})
    add_node(cat, "text", {"ru": "⭐️ Отзывы", "en": "⭐️ Reviews"},
             {"ru": "<b>Отзывы</b>\n\nСкоро здесь будут отзывы наших клиентов.", "en": "<b>Reviews</b>\n\nComing soon."})
    add_node(cat, "text", {"ru": "❓ Вопросы и гарантии", "en": "❓ FAQ & guarantees"},
             {"ru": "<b>Вопросы и гарантии</b>\n\nРаздел скоро будет заполнен.",
              "en": "<b>FAQ & guarantees</b>\n\nComing soon."})
    add_node(cat, "lang", {"ru": "🌐 Поменять язык", "en": "🌐 Change language"})
    add_node(cat, "manager", {"ru": "💬 Помощь менеджера", "en": "💬 Manager help"})


def init() -> None:
    conn.executescript(SCHEMA)
    for key, value in DEFAULT_SETTINGS.items():
        ex("INSERT OR IGNORE INTO settings VALUES (?, ?)", key, json.dumps(value, ensure_ascii=False))
    if "bot" not in {r["name"] for r in q("PRAGMA table_info(orders)")}:
        conn.execute("ALTER TABLE orders ADD COLUMN bot TEXT DEFAULT ''")
    if not q1("SELECT id FROM nodes LIMIT 1"):
        seed()


# ---------- пользователи и заказы ----------

def ensure_user(tg_user) -> dict:
    ex("INSERT OR IGNORE INTO users(id, username, first_name, created_at) VALUES (?, ?, ?, ?)",
       tg_user.id, tg_user.username or "", tg_user.first_name or "", int(time.time()))
    ex("UPDATE users SET username=?, first_name=? WHERE id=?", tg_user.username or "", tg_user.first_name or "", tg_user.id)
    return q1("SELECT * FROM users WHERE id=?", tg_user.id)


def user_lang(user_id: int) -> str:
    row = q1("SELECT lang FROM users WHERE id=?", user_id)
    return row["lang"] if row and row["lang"] in LANGS else "ru"


def set_lang(user_id: int, lang: str) -> None:
    ex("UPDATE users SET lang=? WHERE id=?", lang, user_id)


def create_order(user_id: int, n: dict, bot: str = "") -> int:
    return ex("INSERT INTO orders(user_id, node_id, title, price, created_at, bot) VALUES (?, ?, ?, ?, ?, ?)",
              user_id, n["id"], tr(n["label"], "ru"), n["price"], int(time.time()), bot).lastrowid
