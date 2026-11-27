"""Клиентская часть: нижняя панель, каталог, заказы, профиль."""
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from . import db
from .config import ADMIN_IDS
from .ui import main_keyboard, manager_button, screen, show

router = Router()
STATUS = {"new": "🕐 новый", "paid": "💳 оплачен", "done": "✅ выполнен", "cancelled": "✖️ отменён"}


@router.message(CommandStart())
async def start(m: Message) -> None:
    lang = db.ensure_user(m.from_user)["lang"]
    await m.answer(db.setting("welcome", lang), reply_markup=main_keyboard(lang), parse_mode="HTML")


async def open_catalog(m: Message) -> None:
    await show(m, *screen(db.root(), db.user_lang(m.from_user.id)))


async def my_orders(m: Message) -> None:
    lang = db.user_lang(m.from_user.id)
    orders = db.q("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 20", m.from_user.id)
    if not orders:
        await m.answer(db.setting("orders_empty", lang))
        return
    lines = [f"#{o['id']} · {o['title']}" + (f" · {o['price']}" if o["price"] else "") +
             f"\n{datetime.fromtimestamp(o['created_at']):%d.%m.%Y} · {STATUS.get(o['status'], o['status'])}"
             for o in orders]
    await m.answer(f"<b>{db.setting('btn_orders', lang)}</b>\n\n" + "\n\n".join(lines), parse_mode="HTML")


async def profile(m: Message) -> None:
    lang = db.user_lang(m.from_user.id)
    count = db.q1("SELECT COUNT(*) AS n FROM orders WHERE user_id=?", m.from_user.id)["n"]
    await m.answer(f"<b>{db.setting('btn_profile', lang)}</b>\n\n"
                   f"ID: <code>{m.from_user.id}</code>\n"
                   f"{'Имя' if lang == 'ru' else 'Name'}: {m.from_user.first_name or '—'}\n"
                   f"{'Язык' if lang == 'ru' else 'Language'}: {'Русский' if lang == 'ru' else 'English'}\n"
                   f"{'Заказов' if lang == 'ru' else 'Orders'}: {count}", parse_mode="HTML")


async def manager(m: Message) -> None:
    lang = db.user_lang(m.from_user.id)
    btn = manager_button(lang)
    await m.answer(db.setting("manager_text", lang),
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=[[btn]]) if btn else None)


PANEL = {"btn_catalog": open_catalog, "btn_orders": my_orders, "btn_profile": profile, "btn_manager": manager}


@router.message(F.text)
async def panel(m: Message) -> None:
    db.ensure_user(m.from_user)
    for key, handler in PANEL.items():
        if m.text in db.setting_variants(key):
            await handler(m)
            return
    await m.answer(db.setting("welcome", db.user_lang(m.from_user.id)),
                   reply_markup=main_keyboard(db.user_lang(m.from_user.id)), parse_mode="HTML")


@router.callback_query(F.data.startswith("n:"))
async def open_node(c: CallbackQuery) -> None:
    n = db.node(int(c.data[2:]))
    await c.answer()
    if n:
        await show(c, *screen(n, db.user_lang(c.from_user.id)))


@router.callback_query(F.data.startswith("lang:"))
async def change_lang(c: CallbackQuery) -> None:
    lang = c.data[5:]
    db.set_lang(c.from_user.id, lang)
    await c.answer("✅")
    await c.message.answer("✅ Язык: Русский" if lang == "ru" else "✅ Language: English", reply_markup=main_keyboard(lang))
    await show(c, *screen(db.root(), lang))


@router.callback_query(F.data.startswith("buy:"))
async def buy(c: CallbackQuery, bot: Bot) -> None:
    n = db.node(int(c.data[4:]))
    if not n:
        await c.answer()
        return
    lang = db.user_lang(c.from_user.id)
    me = await bot.me()
    order_id = db.create_order(c.from_user.id, n, f"@{me.username}")
    await c.answer()
    btn = manager_button(lang)
    await c.message.answer(db.setting("buy_text", lang).replace("{order}", str(order_id)),
                           reply_markup=InlineKeyboardMarkup(inline_keyboard=[[btn]]) if btn else None)
    who = f"@{c.from_user.username}" if c.from_user.username else c.from_user.first_name
    for admin in ADMIN_IDS:
        try:
            await bot.send_message(admin, f"🆕 Заказ #{order_id} (бот @{me.username})\n"
                                          f"{db.tr(n['label'], 'ru')} · {n['price'] or '—'}\n"
                                          f"Клиент: {who} (id <code>{c.from_user.id}</code>)", parse_mode="HTML")
        except Exception:
            pass
