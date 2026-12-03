"""Клиентская часть: панель, каталог, оплата, чат с менеджером, заказы, профиль с рефералкой."""
import html
import logging
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from . import db, shop
from .config import ADMIN_IDS
from .ui import b, main_keyboard, photo_input, remember_photo, screen, send, show

router = Router()
log = logging.getLogger(__name__)
STATUS = {"pending": "🕐 ожидает оплаты", "review": "🔎 проверка оплаты", "paid": "💳 оплачен", "done": "✅ выполнен",
          "cancelled": "✖️ отменён", "expired": "⌛️ счёт истёк"}


def u_of(event) -> dict:
    return db.ensure_user(event.from_user)


@router.message(CommandStart())
async def start(m: Message, command: CommandObject) -> None:
    ref = command.args or ""
    referrer = int(ref[4:]) if ref.startswith("ref_") and ref[4:].isdigit() else 0
    u = db.ensure_user(m.from_user, referrer)
    db.set_user(u["id"], mode="")
    if m.chat.type == ChatType.PRIVATE and ref == "support":
        await start_chat(m.bot, m.chat.id, u)
        return
    if m.chat.type == ChatType.PRIVATE and ref.startswith("item_") and ref[5:].isdigit() and len(ref[5:]) < 19:
        n = db.node(int(ref[5:]))
        if n and n["kind"] == "tariff":
            await show(m, *screen(n, u))
            return
    if m.chat.type == ChatType.PRIVATE and ref.startswith("receipt_") and ref[8:].isdigit() and len(ref[8:]) < 19:
        order_id = int(ref[8:])
        if pending_transfer(order_id, u["id"], m.bot.id):
            db.set_user(u["id"], mode=f"receipt:{order_id}")
            await m.answer(db.setting("receipt_ask", u["lang"]).replace("{order}", str(order_id)))
        else:
            await m.answer(db.setting("receipt_unavailable", u["lang"]))
        return
    await m.answer(db.setting("welcome", u["lang"]), reply_markup=main_keyboard(u["lang"]), parse_mode="HTML")


async def open_catalog(m: Message, u: dict) -> None:
    await show(m, *screen(db.root(), u, private=m.chat.type == ChatType.PRIVATE))


async def my_orders(m: Message, u: dict) -> None:
    lang = u["lang"]
    orders = db.q("SELECT * FROM orders WHERE user_id=? AND status!='expired' ORDER BY id DESC LIMIT 15", u["id"])
    if not orders:
        all_node = db.q1("SELECT id FROM nodes WHERE kind='all' LIMIT 1")
        kb = InlineKeyboardMarkup(inline_keyboard=[[b(db.setting("btn_all_catalog", lang), f"n:{all_node['id']}")]]) \
            if all_node else None
        await m.answer(db.setting("orders_empty", lang), reply_markup=kb)
        return
    lines = [f"<b>#{o['id']}</b> · {html.escape(o['title'])} · "
             f"{shop.order_rub(o) + ' ₽' if o['method'] in shop.MANUAL_METHODS else shop.usd(o['amount'])}\n"
             f"{datetime.fromtimestamp(o['created_at']):%d.%m.%Y} · {STATUS.get(o['status'], o['status'])}" for o in orders]
    receipt_buttons = [[b(f"{db.setting('btn_receipt', lang)} #{o['id']}", f"receipt:{o['id']}")]
                       for o in orders if o["status"] == "pending" and o["method"] in shop.MANUAL_METHODS
                       and o["bot_id"] == m.bot.id]
    kb = InlineKeyboardMarkup(inline_keyboard=receipt_buttons) if receipt_buttons else None
    await m.answer(f"<b>{db.setting('btn_orders', lang)}</b>\n\n" + "\n\n".join(lines),
                   parse_mode="HTML", reply_markup=kb)


async def profile(m: Message, u: dict) -> None:
    lang = u["lang"]
    stats = db.q1("SELECT COUNT(*) AS n, COALESCE(SUM(amount + bonus_used), 0) AS s FROM orders "
                  "WHERE user_id=? AND status IN ('paid','done')", u["id"])
    invited = db.q1("SELECT COUNT(*) AS n FROM users WHERE referrer=?", u["id"])["n"]
    link = f"https://t.me/{(await m.bot.me()).username}?start=ref_{u['id']}"
    ref = db.num("ref_percent", 5)
    if lang == "ru":
        text = (f"👤 <b>Профиль</b>\n\nID: <code>{u['id']}</code>\nЗаказов оплачено: {stats['n']} · "
                f"Потрачено: {shop.usd(stats['s'])}\n🎁 Бонусный баланс: {shop.usd(u['bonus'])}\n\n"
                f"🤝 <b>Приглашайте друзей</b>\nПолучайте {ref:g}% от каждой оплаты приглашённого бонусами — ими можно "
                f"оплатить свои заказы.\nПриглашено: {invited}\n\nВаша ссылка:\n{link}")
    else:
        text = (f"👤 <b>Profile</b>\n\nID: <code>{u['id']}</code>\nPaid orders: {stats['n']} · Spent: {shop.usd(stats['s'])}"
                f"\n🎁 Bonus balance: {shop.usd(u['bonus'])}\n\n🤝 <b>Invite friends</b>\nGet {ref:g}% of every payment "
                f"of invited users as bonuses.\nInvited: {invited}\n\nYour link:\n{link}")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=db.setting("btn_share", lang), url=f"https://t.me/share/url?url={link}")],
        [b(db.setting("btn_orders", lang), "orders")]])
    if len(text) <= 1024:
        await send(m.bot, m.chat.id, text, db.inherited_photo(db.root()), kb)
    else:
        await m.answer(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


async def manager(m: Message, u: dict) -> None:
    lang = u["lang"]
    username = db.setting("manager_username").strip()
    text = db.setting("manager_text", lang).replace("{manager}", username or "")
    await m.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[b(db.setting("btn_chat", lang), "chat")]]))


PANEL = {"btn_catalog": open_catalog, "btn_orders": my_orders, "btn_profile": profile, "btn_manager": manager}


async def start_chat(bot: Bot, chat_id: int, u: dict) -> None:
    db.set_user(u["id"], mode="support")
    await bot.send_message(chat_id, db.setting("chat_start", u["lang"]), parse_mode="HTML",
                           reply_markup=InlineKeyboardMarkup(inline_keyboard=[[b(db.setting("btn_end_chat", u["lang"]),
                                                                                  "endchat")]]))


async def relay_to_admins(m: Message, u: dict, title: str) -> None:
    """Сообщение клиента — админам. Ответ админа реплаем на него уйдёт клиенту (см. admin.py)."""
    me = await m.bot.me()
    for admin in ADMIN_IDS:
        try:
            head = await m.bot.send_message(admin, f"{title} · бот @{me.username}\nОт: {shop.who(u['id'])}\n"
                                                   f"<i>Ответьте на сообщение — ответ уйдёт клиенту.</i>",
                                            parse_mode="HTML")
            copy = await m.bot.copy_message(admin, m.chat.id, m.message_id)
            for msg_id in (head.message_id, copy.message_id):
                db.ex("INSERT OR REPLACE INTO support_map VALUES (?, ?, ?, ?)", m.bot.id, admin, msg_id, u["id"])
        except Exception:
            pass


def pending_transfer(order_id: int, user_id: int, bot_id: int) -> dict | None:
    return db.q1("SELECT * FROM orders WHERE id=? AND user_id=? AND bot_id=? "
                 "AND status='pending' AND method IN ('qr', 'card')", order_id, user_id, bot_id)


async def submit_receipt(m: Message, u: dict, order_id: int) -> None:
    lang = u["lang"]
    o = pending_transfer(order_id, u["id"], m.bot.id)
    if not o:
        db.set_user(u["id"], mode="")
        await m.answer(db.setting("receipt_unavailable", lang))
        return
    if not (m.photo or m.document):
        await m.answer(db.setting("receipt_ask", lang).replace("{order}", str(order_id)))
        return
    db.ex("UPDATE orders SET status='review' WHERE id=?", order_id)
    db.set_user(u["id"], mode="")
    forwarded = False
    for admin in ADMIN_IDS:
        try:
            await m.bot.copy_message(admin, m.chat.id, m.message_id)
            await m.bot.send_message(
                admin, f"🧾 <b>Чек по заказу #{order_id}</b> ({shop.MANUAL_METHODS[o['method']]})\n"
                f"{html.escape(o['title'])} · {shop.order_rub(o)} ₽\nКлиент: {shop.who(u['id'])}",
                parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    b("✅ Подтвердить оплату", f"rc:ok:{order_id}"),
                    b("❌ Отклонить", f"rc:no:{order_id}")]]))
            forwarded = True
        except Exception:
            log.exception("Не удалось передать чек заказа #%s администратору %s", order_id, admin)
    if forwarded:
        await m.answer(db.setting("receipt_sent", lang))
        return
    db.ex("UPDATE orders SET status='pending' WHERE id=? AND status='review'", order_id)
    db.ex("UPDATE users SET mode=? WHERE id=? AND mode=''", f"receipt:{order_id}", u["id"])
    await m.answer(db.setting("receipt_retry", lang), reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[b(db.setting("btn_write_manager", lang), "chat")]]))


@router.message()
async def any_message(m: Message) -> None:
    u = u_of(m)
    for key, handler in PANEL.items():
        if m.text and m.text in db.setting_variants(key):
            if key != "btn_manager":
                db.set_user(u["id"], mode="")
            await handler(m, u)
            return
    mode = u["mode"]
    if mode == "support":
        await relay_to_admins(m, u, "💬 Сообщение в чат поддержки")
        return
    if mode.startswith("promo:"):
        code = db.q1("SELECT * FROM promo_codes WHERE code=?", (m.text or "").strip().upper())
        node_id = int(mode[6:])
        db.set_user(u["id"], mode="", promo=code["code"] if code else u["promo"])
        await m.answer((db.setting("promo_ok", u["lang"]).replace("{code}", code["code"])
                        .replace("{percent}", f"{code['percent']:g}")) if code else db.setting("promo_bad", u["lang"]))
        if n := db.node(node_id):
            await show(m, *screen(n, db.user(u["id"])))
        return
    if mode.startswith("receipt:") and m.chat.type == ChatType.PRIVATE:
        await submit_receipt(m, u, int(mode[8:]))
        return
    await m.answer(db.setting("welcome", u["lang"]), reply_markup=main_keyboard(u["lang"]), parse_mode="HTML")


@router.callback_query(F.data.startswith("n:"))
async def open_node(c: CallbackQuery) -> None:
    u = u_of(c)
    n = db.node(int(c.data[2:]))
    await c.answer()
    if not n:
        return
    if n["kind"] == "manager":
        db.set_user(u["id"], mode="support")
    await show(c, *screen(n, u, private=c.message.chat.type == ChatType.PRIVATE))


@router.callback_query(F.data.startswith("all:"))
async def all_page(c: CallbackQuery) -> None:
    _, node_id, page = c.data.split(":")
    await c.answer()
    if n := db.node(int(node_id)):
        await show(c, *screen(n, u_of(c), int(page)))


@router.callback_query(F.data == "chat")
async def chat(c: CallbackQuery) -> None:
    await c.answer()
    await start_chat(c.bot, c.message.chat.id, u_of(c))


@router.callback_query(F.data == "endchat")
async def end_chat(c: CallbackQuery) -> None:
    u = u_of(c)
    db.set_user(u["id"], mode="")
    await c.answer()
    await c.message.answer(db.setting("chat_end", u["lang"]))


@router.callback_query(F.data == "orders")
async def orders_cb(c: CallbackQuery) -> None:
    await c.answer()
    await my_orders(c.message, u_of(c))


@router.callback_query(F.data == "profile", F.message.chat.type == ChatType.PRIVATE)
async def profile_cb(c: CallbackQuery) -> None:
    await c.answer()
    await profile(c.message, u_of(c))


@router.callback_query(F.data.startswith("lang:"))
async def change_lang(c: CallbackQuery) -> None:
    lang = c.data[5:]
    db.set_user(c.from_user.id, lang=lang)
    await c.answer("✅")
    await c.message.answer("✅ Язык: Русский" if lang == "ru" else "✅ Language: English", reply_markup=main_keyboard(lang))
    await show(c, *screen(db.root(), u_of(c), private=c.message.chat.type == ChatType.PRIVATE))


@router.callback_query(F.data.startswith("promo:"))
async def promo(c: CallbackQuery) -> None:
    u = u_of(c)
    db.set_user(u["id"], mode=f"promo:{c.data[6:]}")
    await c.answer()
    await c.message.answer(db.setting("promo_ask", u["lang"]))


@router.callback_query(F.data.startswith("bonus:"))
async def bonus(c: CallbackQuery) -> None:
    u = u_of(c)
    db.set_user(u["id"], use_bonus=0 if u["use_bonus"] else 1)
    await c.answer()
    if n := db.node(int(c.data[6:])):
        await show(c, *screen(n, db.user(u["id"])))


@router.callback_query(F.data.regexp(r"^receipt:\d+$"), F.message.chat.type == ChatType.PRIVATE)
async def select_receipt(c: CallbackQuery) -> None:
    order_id = int(c.data[8:])
    u = u_of(c)
    lang = u["lang"]
    if not pending_transfer(order_id, u["id"], c.bot.id):
        await c.answer(db.setting("receipt_unavailable", lang), show_alert=True)
        return
    db.set_user(u["id"], mode=f"receipt:{order_id}")
    await c.answer()
    await c.message.answer(db.setting("receipt_ask", lang).replace("{order}", str(order_id)))


@router.callback_query(F.data.regexp(r"^pay:[a-z]+:\d+$"), F.message)
async def pay(c: CallbackQuery) -> None:
    _, method, node_id = c.data.split(":")
    u, n = u_of(c), db.node(int(node_id))
    lang = u["lang"]
    if c.message.chat.type != ChatType.PRIVATE:
        await c.answer("Откройте бота в личном чате." if lang == "ru" else "Open the bot in a private chat.",
                       show_alert=True)
        return
    if not n or n["kind"] != "tariff" or method not in shop.pay_methods():
        await c.answer("Способ оплаты недоступен" if lang == "ru" else "Payment method unavailable", show_alert=True)
        return
    qr = db.setting("qr_photo") if method == "qr" else ""
    media = photo_input(c.bot, qr) if qr else None
    if method == "qr" and not media:
        await c.answer("QR недоступен" if lang == "ru" else "QR code unavailable", show_alert=True)
        return
    details = db.setting("card_details")
    me = await c.bot.me()
    order = shop.create_order(c.bot, u, n, method, me.username)
    if order["amount"] <= 0:  # всё покрыли бонусы
        await c.answer()
        await shop.mark_paid(c.bot, order["id"])
        return
    order_id = order["id"]
    text = db.setting(f"{method}_text", lang).replace("{order}", str(order_id)).replace("{rub}", shop.order_rub(order))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [b(db.setting("btn_receipt", lang), f"receipt:{order_id}")],
        [b(db.setting("btn_write_manager", lang), "chat")],
    ])
    db.set_user(u["id"], mode=f"receipt:{order_id}")
    await c.answer()
    if method == "qr":
        msg = await c.message.answer_photo(media, caption=text, parse_mode="HTML", reply_markup=keyboard)
        remember_photo(c.bot, qr, msg)
    else:
        await c.message.answer(text.replace("{details}", html.escape(details)), parse_mode="HTML", reply_markup=keyboard)
