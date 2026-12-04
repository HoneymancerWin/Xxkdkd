"""База: дерево меню (кнопки, тексты, фото, цены), настройки, пользователи, заказы, промокоды.

Подписи и тексты хранятся по языкам: {"ru": "...", "en": "..."}. Если перевода нет — берётся русский.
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
  url TEXT DEFAULT '', price REAL DEFAULT 0, cols INTEGER DEFAULT 1, emoji_id TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, lang TEXT DEFAULT 'ru', created_at INTEGER,
  referrer INTEGER DEFAULT 0, bonus REAL DEFAULT 0, promo TEXT DEFAULT '', use_bonus INTEGER DEFAULT 0,
  mode TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, node_id INTEGER, title TEXT, base REAL, amount REAL,
  promo TEXT DEFAULT '', bonus_used REAL DEFAULT 0, method TEXT DEFAULT '', status TEXT DEFAULT 'pending',
  ext_id TEXT DEFAULT '', link TEXT DEFAULT '', bot_id INTEGER DEFAULT 0, bot TEXT DEFAULT '',
  created_at INTEGER, paid_at INTEGER DEFAULT 0, amount_rub INTEGER,
  payment_instructions TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS promo_codes(code TEXT PRIMARY KEY, percent REAL, uses INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS support_map(
  bot_id INTEGER, chat_id INTEGER, msg_id INTEGER, user_id INTEGER, PRIMARY KEY(bot_id, chat_id, msg_id));
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER UNIQUE NOT NULL, user_id INTEGER NOT NULL,
  date TEXT NOT NULL, stars INTEGER NOT NULL CHECK(stars BETWEEN 1 AND 5), text TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending');
"""

L = lambda ru, en=None: {"ru": ru, "en": en or ru}

# Тексты и подписи вне каталога. Меняются в боте: /admin → «Кнопки и тексты»
DEFAULT_SETTINGS = {
    "btn_catalog": L("📦 Каталог", "📦 Catalog"),
    "btn_orders": L("🛒 Мои заказы", "🛒 My orders"),
    "btn_profile": L("👤 Профиль", "👤 Profile"),
    "btn_manager": L("👨‍💼 Помощь менеджера", "👨‍💼 Manager help"),
    "btn_back": L("◀️ Назад", "◀️ Back"),
    "btn_next": L("Далее ▶️", "Next ▶️"),
    "btn_home": L("⬅️ В главное меню", "⬅️ Main menu"),
    "btn_sections": L("⬅️ Все разделы", "⬅️ All sections"),
    "btn_pay_qr": L("📷 Оплатить по QR (СБП)", "📷 Pay by QR (SBP)"),
    "btn_pay_card": L("💳 Получить реквизиты", "💳 Get bank details"),
    "btn_receipt": L("🧾 Отправить чек", "🧾 Send receipt"),
    "btn_write_manager": L("👨‍💼 Написать менеджеру", "👨‍💼 Message the manager"),
    "btn_promo": L("🏷 Ввести промокод", "🏷 Enter promo code"),
    "btn_bonus_on": L("🎁 Списать бонусы", "🎁 Use bonuses"),
    "btn_bonus_off": L("🎁 Не списывать бонусы", "🎁 Don't use bonuses"),
    "btn_chat": L("💬 Написать в боте", "💬 Chat in the bot"),
    "btn_end_chat": L("✖️ Завершить диалог", "✖️ End chat"),
    "btn_share": L("📤 Поделиться ссылкой", "📤 Share link"),
    "btn_all_catalog": L("🛍 Весь каталог", "🛍 Full catalog"),
    "welcome": L(
        "👋 <b>Добро пожаловать в CLAUDE VERIFICATION!</b>\n\n"
        "Помогаем с подписками и настройкой двух сервисов, а также предлагаем <b>готовые аккаунты</b>:\n\n"
        "🟠 <b>Claude</b> — настройка вашего аккаунта, оформление PRO и MAX, Claude Team\n"
        "🟢 <b>Codex</b> — подписки и тарифы Go, Plus, Pro, Business\n\n"
        "✦ Готовые аккаунты\n✦ Настройка и консультации\n✦ Оформление и продление подписок\n\n"
        "💳 Оплата: по QR-коду или банковским реквизитам\n👨‍💼 Менеджер на связи прямо в этом чате\n\n"
        "Выберите раздел кнопками ниже ↓\n\n<i>Независимый сервис, не связан с Anthropic и OpenAI.</i>",
        "👋 <b>Welcome to CLAUDE VERIFICATION!</b>\n\nWe help with subscriptions and setup for two services "
        "and offer <b>ready accounts</b>.\n\n💳 Payment: by QR code or bank transfer\n"
        "👨‍💼 A manager is available right in this chat\n\nChoose a section below ↓\n\n"
        "<i>Independent service, not affiliated with Anthropic or OpenAI.</i>"),
    "manager_text": L("Здравствуйте!\n\nЕсли возникнут вопросы, обращайтесь {manager}",
                      "Hello!\n\nIf you have any questions, contact {manager}"),
    "chat_start": L("👨‍💼 <b>Чат с менеджером</b>\n\nНапишите ваш вопрос (можно текстом, фото или файлом) — "
                    "менеджер ответит прямо здесь, в боте.\n\nЗавершить диалог — кнопка ниже.",
                    "👨‍💼 <b>Chat with a manager</b>\n\nWrite your question (text, photo or file) — "
                    "the manager will reply right here.\n\nEnd the chat with the button below."),
    "chat_end": L("Диалог с менеджером завершён. Вернуться: «📦 Каталог».",
                  "Chat with the manager ended. Back: «📦 Catalog»."),
    "pay_note": L("Выберите способ оплаты 👇", "Choose a payment method 👇"),
    "card_text": L("💳 <b>Перевод по реквизитам</b>\n\nЗаказ #{order} · к оплате <b>{rub} ₽</b>\n\n{details}\n\n"
                   "После перевода пришлите чек. Менеджер проверит оплату.",
                   "💳 <b>Bank transfer</b>\n\nOrder #{order} · amount <b>{rub} ₽</b>\n\n{details}\n\n"
                   "Send your receipt after the transfer. The manager will verify the payment."),
    "receipt_ask": L("Пришлите чек по заказу #{order} фото или файлом.",
                     "Send your receipt for order #{order} as a photo or file."),
    "usdt_receipt_ask": L("Пришлите TXID (хеш транзакции) по заказу #{order} или приложите скриншот перевода.",
                          "Send the transaction ID for order #{order}, or attach a screenshot of the transfer."),
    "receipt_unavailable": L("Этот заказ больше не ожидает чек.", "This order is no longer waiting for a receipt."),
    "receipt_retry": L("Не удалось передать чек менеджеру. Попробуйте ещё раз или напишите в поддержку.",
                       "The receipt could not be sent to the manager. Try again or contact support."),
    "qr_text": L("📷 <b>Оплата по QR (СБП)</b>\n\nЗаказ #{order} · к оплате <b>{rub} ₽</b>\n\n"
                 "Отсканируйте QR-код в приложении банка и оплатите.\nПосле оплаты <b>пришлите сюда скриншот чека</b> — "
                 "менеджер проверит и подтвердит заказ.",
                 "📷 <b>SBP QR payment</b>\n\nOrder #{order} · amount <b>{rub} ₽</b>\n\n"
                 "Scan the QR code in your banking app and pay.\nThen <b>send a screenshot of the receipt here</b>."),
    "usdt_text": L("💎 <b>Оплата в USDT</b>\n\nЗаказ #{order} · к оплате <b>{amount}</b>\n\n{details}\n\n"
                   "Переведите USDT в указанной сети, затем отправьте TXID или скриншот перевода. Менеджер проверит оплату.",
                   "💎 <b>USDT payment</b>\n\nOrder #{order} · amount <b>{amount}</b>\n\n{details}\n\n"
                   "Send USDT on the specified network and submit the transaction ID or a screenshot for verification."),
    "receipt_sent": L("✅ Чек получен. Менеджер проверит оплату и подтвердит заказ.",
                      "✅ Receipt received. The manager will check the payment and confirm the order."),
    "paid_text": L("✅ Оплата получена! Заказ #{order} оплачен.\nМенеджер скоро свяжется с вами в этом чате.",
                   "✅ Payment received! Order #{order} is paid.\nThe manager will contact you here soon."),
    "rejected_text": L("❌ Оплата по заказу #{order} не подтверждена. Напишите менеджеру, если это ошибка.",
                       "❌ Payment for order #{order} was not confirmed. Message the manager if this is a mistake."),
    "orders_empty": L("Заказов пока нет. Загляните в «📦 Каталог» ✨", "No orders yet. Check out «📦 Catalog» ✨"),
    "promo_ask": L("Пришлите промокод сообщением.", "Send the promo code as a message."),
    "promo_ok": L("✅ Промокод {code} применён: −{percent}%", "✅ Promo code {code} applied: −{percent}%"),
    "promo_bad": L("❌ Такого промокода нет.", "❌ Unknown promo code."),
    "lang_choose": L("Выберите язык:", "Choose your language:"),
    "manager_username": {"ru": ""},
    "rate": {"ru": "100"},
    "promo_percent": {"ru": "10"},
    "promo_until": {"ru": ""},
    "ref_percent": {"ru": "5"},
    "qr_photo": {"ru": ""},
    "card_details": {"ru": ""},
}


def q(sql: str, *args) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def q1(sql: str, *args) -> dict | None:
    row = conn.execute(sql, args).fetchone()
    return dict(row) if row else None


def ex(sql: str, *args) -> sqlite3.Cursor:
    return conn.execute(sql, args)


def tr(value: str | dict | None, lang: str) -> str:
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
    row = q1("SELECT value FROM settings WHERE key=?", key)
    return {v for v in json.loads(row["value"] if row else "{}").values() if v}


def num(key: str, default: float = 0) -> float:
    try:
        return float(setting(key).replace(",", ".").replace(" ", ""))
    except ValueError:
        return default


# ---------- меню ----------

def node(node_id: int) -> dict | None:
    return q1("SELECT * FROM nodes WHERE id=?", node_id)


def root() -> dict:
    return q1("SELECT * FROM nodes WHERE parent_id IS NULL ORDER BY id LIMIT 1")


def children(node_id: int) -> list[dict]:
    return q("SELECT * FROM nodes WHERE parent_id=? ORDER BY sort, id", node_id)


def add_node(parent_id: int | None, kind: str, label: dict, text: dict | None = None,
             price: float = 0, photo: str = "", cols: int = 1) -> int:
    sort = q1("SELECT COALESCE(MAX(sort), 0) + 1 AS s FROM nodes WHERE parent_id IS ?", parent_id)["s"]
    return ex("INSERT INTO nodes(parent_id, sort, kind, label, text, price, photo, cols) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
              parent_id, sort, kind, json.dumps(label, ensure_ascii=False), json.dumps(text or {}, ensure_ascii=False),
              price, photo, cols).lastrowid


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
    """Все товары в порядке меню (обход дерева)."""
    out = []

    def walk(node_id: int) -> None:
        for c in children(node_id):
            if c["kind"] == "tariff":
                out.append(c)
            walk(c["id"])
    walk(root()["id"])
    return out


def inherited_photo(n: dict) -> str:
    """Фото пункта; если нет — берём у ближайшего родителя (как картинка раздела Claude во всех его категориях)."""
    while n:
        if n["photo"]:
            return "" if n["photo"] == "none" else n["photo"]
        n = node(n["parent_id"]) if n["parent_id"] else None
    return ""


def seed() -> None:
    """Стартовое меню, перенесённое со старого бота. Дальше всё меняется в боте через /admin."""
    def cat_text(title: str) -> dict:
        return L(f"✦ <b>{title.upper()}</b>\n\nВыберите услугу:", f"✦ <b>{title.upper()}</b>\n\nChoose a service:")

    root_id = add_node(None, "menu", L("Каталог", "Catalog"), L(
        "✦ <b>CLAUDE × CODEX · подписки, аккаунты, настройка</b>\n\nВыберите направление: 🟠 Claude или 🟢 Codex. "
        "Внутри — подписки, готовые аккаунты и помощь с настройкой.\n\n💳 Оплата по QR или реквизитам · Поддержка менеджера",
        "✦ <b>CLAUDE × CODEX · subscriptions, accounts, setup</b>\n\nChoose: 🟠 Claude or 🟢 Codex. Inside — "
        "subscriptions, ready accounts and setup help.\n\n💳 QR or bank transfer · Manager support"),
        photo="asset:catalog.jpg", cols=2)

    claude = add_node(root_id, "menu", L("🟠 Claude"), L("🟠 <b>Claude</b>\n\nВыберите категорию:\n\nСтр. 1 / 2",
                                                         "🟠 <b>Claude</b>\n\nChoose a category:\n\nPage 1 / 2"),
                      photo="asset:claude.jpg")
    ready = add_node(claude, "menu", L("✦ Готовые аккаунты", "✦ Ready accounts"), cat_text("Готовые аккаунты"))
    add_node(ready, "tariff", L("Готовый аккаунт PRO", "Ready PRO account"), price=70)
    add_node(ready, "tariff", L("Готовый аккаунт MAX", "Ready MAX account"), price=180)
    add_node(claude, "menu", L("✦ Настройка аккаунта", "✦ Account setup"),
             L("✦ <b>НАСТРОЙКА АККАУНТА</b>\n\nРаздел обновляется — напишите менеджеру, он подскажет.",
               "✦ <b>ACCOUNT SETUP</b>\n\nThis section is being updated — message the manager."))
    training = add_node(claude, "menu", L("✦ Обучение", "✦ Training"), cat_text("Обучение"))
    for ru, en, price in (("Обучение работе с Claude", "Claude training", 60),
                          ("Разбор и улучшение промптов", "Prompt review & improvement", 45)):
        add_node(training, "tariff", L(ru, en), price=price)
    subs = add_node(claude, "menu", L("✦ Подписки", "✦ Subscriptions"), cat_text("Подписки"))
    for ru, en, price in (("Настройка аккаунта и PRO", "Account setup + PRO", 50),
                          ("Настройка аккаунта и MAX", "Account setup + MAX", 165),
                          ("Оформление PRO", "PRO subscription", 30), ("Оформление MAX", "MAX subscription", 125),
                          ("Продление PRO", "PRO renewal", 30), ("Продление MAX", "MAX renewal", 125),
                          ("Настройка Claude Team", "Claude Team setup", 60)):
        add_node(subs, "tariff", L(ru, en), price=price)
    page2 = add_node(claude, "menu", L("Далее ▶️", "Next ▶️"), L("🟠 <b>Claude</b>\n\nВыберите категорию:\n\nСтр. 2 / 2",
                                                                 "🟠 <b>Claude</b>\n\nChoose a category:\n\nPage 2 / 2"))
    services = add_node(page2, "menu", L("✦ Услуги", "✦ Services"), cat_text("Услуги"))
    for ru, en, price in (("Помощь с API-ключом", "API key help", 35), ("Консультация по Claude", "Claude consultation", 25),
                          ("Разбан", "Account unban help", 125)):
        add_node(services, "tariff", L(ru, en), price=price)

    codex = add_node(root_id, "menu", L("🟢 Codex"), L("🟢 <b>Codex</b>\n\nВыберите категорию:",
                                                      "🟢 <b>Codex</b>\n\nChoose a category:"), photo="asset:codex.jpg")
    codex_subs = add_node(codex, "menu", L("✦ Codex · Подписки", "✦ Codex · Subscriptions"), cat_text("Codex · подписки"))
    for name, price in (("Codex · Go", 10), ("Codex · Plus", 23), ("Codex · Pro", 110), ("Codex · Pro ×2 лимиты", 210),
                        ("Codex · Pro MAX", 510), ("Codex · Business Standard", 30), ("Codex · Business Premium", 125)):
        add_node(codex_subs, "tariff", L(name), price=price)

    add_node(root_id, "all", L("🛍 Весь каталог", "🛍 Full catalog"),
             L("🛍 <b>Весь каталог</b>\n\nВыберите услугу:", "🛍 <b>Full catalog</b>\n\nChoose a service:"))
    add_node(root_id, "text", L("⭐️ Отзывы", "⭐️ Reviews"),
             L("⭐️ <b>Отзывы</b>\n\nЗдесь будут отзывы наших клиентов.", "⭐️ <b>Reviews</b>\n\nCustomer reviews."))
    faq = add_node(root_id, "menu", L("❗️ Вопросы и гарантии", "❗️ FAQ & guarantees"),
                   L("❗️ <b>Вопросы и гарантии</b>\n\nВыберите вопрос:", "❗️ <b>FAQ & guarantees</b>\n\nChoose a question:"))
    for q_ru, a_ru in (
        ("Как оформить заказ?", "Выберите услугу в каталоге и способ оплаты. При желании примените промокод или бонусы. "
                                "Оплатите по QR или реквизитам и отправьте чек на проверку менеджеру."),
        ("Как быстро выполняется услуга?", "После оплаты менеджер сразу получает уведомление и связывается с вами "
                                           "в этом чате. Точные сроки зависят от услуги."),
        ("Что если услугу нельзя выполнить?", "Напишите менеджеру («👨‍💼 Помощь менеджера»): вопросы отмены и возврата "
                                              "решаются индивидуально с учётом статуса заказа."),
        ("Как работают бонусы и промокоды?", "Бонусы начисляются за оплаченные заказы приглашённых друзей (ссылка "
                                             "в «👤 Профиль») и списываются при оформлении. Промокод вводится на "
                                             "экране оформления."),
    ):
        add_node(faq, "text", L(q_ru), L(f"❗️ <b>{q_ru}</b>\n\n{a_ru}"))
    add_node(faq, "manager", L("👨‍💼 Помощь менеджера", "👨‍💼 Manager help"))
    add_node(root_id, "lang", L("🌐 Change language"))
    add_node(root_id, "manager", L("👨‍💼 Помощь менеджера", "👨‍💼 Manager help"))


def init() -> None:
    conn.executescript(SCHEMA)
    if "emoji_id" not in {column["name"] for column in q("PRAGMA table_info(nodes)")}:
        ex("ALTER TABLE nodes ADD COLUMN emoji_id TEXT NOT NULL DEFAULT ''")
    if "amount_rub" not in {column["name"] for column in q("PRAGMA table_info(orders)")}:
        ex("ALTER TABLE orders ADD COLUMN amount_rub INTEGER")
    if "request_id" not in {column["name"] for column in q("PRAGMA table_info(orders)")}:
        ex("ALTER TABLE orders ADD COLUMN request_id TEXT")
    if "payment_instructions" not in {column["name"] for column in q("PRAGMA table_info(orders)")}:
        ex("ALTER TABLE orders ADD COLUMN payment_instructions TEXT NOT NULL DEFAULT ''")
    ex("CREATE UNIQUE INDEX IF NOT EXISTS order_request ON orders(bot_id, user_id, request_id)")
    for key, value in DEFAULT_SETTINGS.items():
        ex("INSERT OR IGNORE INTO settings VALUES (?, ?)", key, json.dumps(value, ensure_ascii=False))
    for lang, old in (
        ("ru", "❗️ Перед оплатой напишите менеджеру, чтобы уточнить детали заказа.\n\nСпособ оплаты 👇"),
        ("en", "❗️ Before paying, message the manager to clarify the order details.\n\nPayment method 👇"),
    ):
        if setting("pay_note", lang) == old:
            set_setting("pay_note", lang, DEFAULT_SETTINGS["pay_note"][lang])
    for old, new in (
        ("💎 Оплата: USDT (автоматически) или СБП по QR-коду", "💳 Оплата: по QR-коду или банковским реквизитам"),
        ("💎 Payment: USDT (automatic) or SBP QR code", "💳 Payment: by QR code or bank transfer"),
    ):
        ex("UPDATE settings SET value=replace(value, ?, ?) WHERE key='welcome' AND instr(value, ?) > 0", old, new, old)
    for old, new in (
        ("💎 Оплата: USDT или СБП", "💳 Оплата по QR или реквизитам"),
        ("💎 Payment: USDT or SBP", "💳 QR or bank transfer"),
        ("Оплата в USDT определяется автоматически, по QR — после проверки чека менеджером.",
         "Оплатите по QR или реквизитам и отправьте чек на проверку менеджеру."),
    ):
        ex("UPDATE nodes SET text=replace(text, ?, ?) WHERE instr(text, ?) > 0", old, new, old)
    if not q1("SELECT id FROM nodes LIMIT 1"):
        seed()


# ---------- пользователи ----------

def ensure_user(tg_user, referrer: int = 0) -> dict:
    is_new = not q1("SELECT id FROM users WHERE id=?", tg_user.id)
    if is_new:
        ref = referrer if referrer and referrer != tg_user.id and q1("SELECT id FROM users WHERE id=?", referrer) else 0
        ex("INSERT INTO users(id, username, first_name, created_at, referrer) VALUES (?, ?, ?, ?, ?)",
           tg_user.id, tg_user.username or "", tg_user.first_name or "", int(time.time()), ref)
    else:
        ex("UPDATE users SET username=?, first_name=? WHERE id=?", tg_user.username or "", tg_user.first_name or "",
           tg_user.id)
    return user(tg_user.id)


def user(user_id: int) -> dict | None:
    return q1("SELECT * FROM users WHERE id=?", user_id)


def user_lang(user_id: int) -> str:
    row = user(user_id)
    return row["lang"] if row and row["lang"] in LANGS else "ru"


def set_user(user_id: int, **fields) -> None:
    sets = ", ".join(f"{k}=?" for k in fields)
    ex(f"UPDATE users SET {sets} WHERE id=?", *fields.values(), user_id)
