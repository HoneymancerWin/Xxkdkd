"""Клиентская часть: панель, каталог, оплата, чат с менеджером, заказы, профиль с рефералкой."""
import html
import logging
import re
from datetime import datetime, timezone

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, ReplyKeyboardRemove

from . import db, shop
from .config import ADMIN_IDS
from .ui import b, main_keyboard, photo_input, remember_photo, review_page, review_photo_ref, screen, send, show

router = Router()
log = logging.getLogger(__name__)
STATUS = {"pending": "🕐 ожидает оплаты", "review": "🔎 проверка оплаты", "paid": "💳 оплачен", "done": "✅ выполнен",
          "cancelled": "✖️ отменён", "expired": "⌛️ счёт истёк", "awaiting_details": "⌛️ ожидает выдачи"}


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
    if m.chat.type == ChatType.PRIVATE and ref.startswith("payment_") and ref[8:].isdigit() and len(ref[8:]) < 19:
        order = pending_transfer(int(ref[8:]), u["id"], m.bot.id)
        if order:
            await show_transfer_instructions(m, u, order)
        else:
            await m.answer(db.setting("receipt_unavailable", u["lang"]))
        return
    if m.chat.type == ChatType.PRIVATE and ref.startswith("support_") and ref[8:].isdigit() and len(ref[8:]) < 19:
        order = db.q1("SELECT id FROM orders WHERE id=? AND user_id=?", int(ref[8:]), u["id"])
        await start_chat(m.bot, m.chat.id, u, order["id"] if order else None)
        return
    if m.chat.type == ChatType.PRIVATE and ref == "review":
        await offer_review(m, u)
        return
    if m.chat.type == ChatType.PRIVATE and ref.startswith("receipt_") and ref[8:].isdigit() and len(ref[8:]) < 19:
        order_id = int(ref[8:])
        if order := pending_transfer(order_id, u["id"], m.bot.id):
            db.set_user(u["id"], mode=f"receipt:{order_id}")
            await m.answer(receipt_prompt(order, u["lang"]))
        else:
            await m.answer(db.setting("receipt_unavailable", u["lang"]))
        return
    private = m.chat.type == ChatType.PRIVATE
    panel = ReplyKeyboardRemove() if private else main_keyboard(u["lang"])
    await m.answer(db.setting("welcome", u["lang"]), reply_markup=panel, parse_mode="HTML")
    if private:
        await open_catalog(m, u)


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
             f"{shop.order_payment_amount(o)}\n"
             f"{datetime.fromtimestamp(o['created_at']):%d.%m.%Y} · {STATUS.get(o['status'], o['status'])}" for o in orders]
    receipt_buttons = [[b(f"{receipt_label(o, lang)} #{o['id']}", f"receipt:{o['id']}")]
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


async def start_chat(bot: Bot, chat_id: int, u: dict, order_id: int | None = None) -> None:
    db.set_user(u["id"], mode=f"support:{order_id}" if order_id else "support")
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
    order = db.q1("SELECT * FROM orders WHERE id=? AND user_id=? AND bot_id=? AND status='pending'",
                  order_id, user_id, bot_id)
    return order if order and order["method"] in shop.MANUAL_METHODS else None


def receipt_prompt(order: dict, lang: str) -> str:
    key = "usdt_receipt_ask" if order["method"] == "usdt" else "receipt_ask"
    return db.setting(key, lang).replace("{order}", str(order["id"]))


def receipt_label(order: dict, lang: str) -> str:
    if order["method"] == "usdt":
        return "Отправить TXID или скриншот" if lang == "ru" else "Send TXID or screenshot"
    return db.setting("btn_receipt", lang)


async def submit_receipt(m: Message, u: dict, order_id: int) -> None:
    lang = u["lang"]
    o = pending_transfer(order_id, u["id"], m.bot.id)
    if not o:
        db.set_user(u["id"], mode="")
        await m.answer(db.setting("receipt_unavailable", lang))
        return
    txid = o["method"] == "usdt" and re.fullmatch(r"[-a-zA-Z0-9_+/=]{32,128}", (m.text or "").strip())
    if not (m.photo or m.document or txid):
        await m.answer(receipt_prompt(o, lang))
        return
    db.ex("UPDATE orders SET status='review' WHERE id=?", order_id)
    db.set_user(u["id"], mode="")
    forwarded = False
    for admin in ADMIN_IDS:
        try:
            await m.bot.copy_message(admin, m.chat.id, m.message_id)
            await m.bot.send_message(
                admin, f"🧾 <b>Чек по заказу #{order_id}</b> ({shop.MANUAL_METHODS[o['method']]})\n"
                f"{html.escape(o['title'])} · {shop.order_payment_amount(o)}\nКлиент: {shop.who(u['id'])}",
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


def reviewable_order(user_id: int) -> dict | None:
    return db.q1("SELECT id FROM orders WHERE user_id=? AND status='done' "
                 "AND NOT EXISTS (SELECT 1 FROM feedback WHERE order_id=orders.id) ORDER BY id DESC LIMIT 1", user_id)


async def offer_review(m: Message, u: dict) -> None:
    order = reviewable_order(u["id"])
    ru = u["lang"] == "ru"
    if not order:
        await m.answer("Оставить отзыв можно после выполнения заказа." if ru else "You can review a completed order.")
        return
    buttons = [b(str(stars), f"feedback:{order['id']}:{stars}") for stars in range(1, 6)]
    await m.answer((f"Оцените заказ #{order['id']} от 1 до 5." if ru else f"Rate order #{order['id']} from 1 to 5."),
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=[buttons]))


async def receive_review(m: Message, u: dict, mode: str) -> None:
    _, order_id, stars = mode.split(":")
    ru = u["lang"] == "ru"
    text = (m.text or "").strip()
    if not 1 <= len(text) <= 500:
        await m.answer("Пришлите отзыв текстом до 500 символов." if ru else "Send a text review up to 500 characters.")
        return
    date = datetime.now(timezone.utc).date().isoformat()
    result = db.ex("INSERT OR IGNORE INTO feedback(order_id, user_id, date, stars, text) "
                   "SELECT id, user_id, ?, ?, ? FROM orders WHERE id=? AND user_id=? AND status='done'",
                   date, int(stars), text, int(order_id), u["id"])
    db.set_user(u["id"], mode="")
    if not result.rowcount:
        await m.answer("Отзыв по этому заказу уже отправлен или заказ недоступен." if ru else "This order cannot be reviewed again.")
        return
    await m.answer("Спасибо! Отправили отзыв на проверку." if ru else "Thanks! Your review was sent for moderation.")
    review_id = result.lastrowid
    await shop.notify_admins(m.bot, f'⭐️ <b>Отзыв по заказу #{order_id}</b> · {stars}/5\n\n{html.escape(text)}',
                             InlineKeyboardMarkup(inline_keyboard=[[
                                 b("Опубликовать", f"fb:published:{review_id}"), b("Отклонить", f"fb:rejected:{review_id}")]]))


@router.callback_query(F.data.regexp(r"^reviews:\d+:\d+$"))
async def change_review_page(c: CallbackQuery) -> None:
    _, node_id, page = c.data.split(":")
    await c.answer()
    n = db.node(int(node_id))
    if n and n["kind"] == "text" and n["parent_id"] == db.root()["id"] and "отзыв" in db.tr(n["label"], "ru").casefold():
        await show(c, *review_page(n, u_of(c)["lang"], int(page)))


@router.callback_query(F.data == "reviewphoto", F.message.chat.type == ChatType.PRIVATE)
async def review_photo(c: CallbackQuery) -> None:
    await c.answer()
    await send(c.bot, c.message.chat.id, "Скриншот отзыва · 01.12.2026", review_photo_ref(), None)


@router.callback_query(F.data == "feedback", F.message.chat.type == ChatType.PRIVATE)
async def review_offer(c: CallbackQuery) -> None:
    await c.answer()
    await offer_review(c.message, u_of(c))


@router.callback_query(F.data.regexp(r"^feedback:\d+:[1-5]$"), F.message.chat.type == ChatType.PRIVATE)
async def review_rating(c: CallbackQuery) -> None:
    u = u_of(c)
    order_id, stars = c.data.split(":")[1:]
    order = db.q1("SELECT id FROM orders WHERE id=? AND user_id=? AND status='done' "
                  "AND NOT EXISTS (SELECT 1 FROM feedback WHERE order_id=orders.id)", int(order_id), u["id"])
    ru = u["lang"] == "ru"
    if not order:
        await c.answer("Заказ недоступен." if ru else "Order unavailable.", show_alert=True)
        return
    db.set_user(u["id"], mode=f"feedback:{order_id}:{stars}")
    await c.answer()
    await c.message.answer("Напишите отзыв одним сообщением до 500 символов." if ru else "Write your review in a single message (up to 500 characters).")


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
    if mode == "support" or mode.startswith("support:"):
        order_id = mode.partition(":")[2]
        suffix = f" · заказ #{order_id}" if order_id else ""
        await relay_to_admins(m, u, "💬 Сообщение в чат поддержки" + suffix)
        return
    if mode.startswith("feedback:") and m.chat.type == ChatType.PRIVATE:
        await receive_review(m, u, mode)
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
    if m.chat.type == ChatType.PRIVATE:
        await open_catalog(m, u)
    else:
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
    private = c.message.chat.type == ChatType.PRIVATE
    panel = ReplyKeyboardRemove() if private else main_keyboard(lang)
    await c.message.answer("✅ Язык: Русский" if lang == "ru" else "✅ Language: English", reply_markup=panel)
    await show(c, *screen(db.root(), u_of(c), private=private))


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
    order = pending_transfer(order_id, u["id"], c.bot.id)
    if not order:
        await c.answer(db.setting("receipt_unavailable", lang), show_alert=True)
        return
    db.set_user(u["id"], mode=f"receipt:{order_id}")
    await c.answer()
    await c.message.answer(receipt_prompt(order, lang))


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
    me = await c.bot.me()
    order = shop.create_order(c.bot, u, n, method, me.username)
    if order["amount"] <= 0:  # всё покрыли бонусы
        await c.answer()
        await shop.mark_paid(c.bot, order["id"])
        return
    await c.answer()
    await show_transfer_instructions(c.message, u, order)


async def show_transfer_instructions(m: Message, u: dict, order: dict) -> None:
    if not await send_transfer_instructions(m.bot, u, order):
        lang = u["lang"]
        text = "Способ оплаты недоступен. Напишите менеджеру." if lang == "ru" else "Payment method unavailable. Contact support."
        await m.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[b(db.setting("btn_write_manager", lang), "chat")]]))


async def send_transfer_instructions(bot: Bot, u: dict, order: dict) -> bool:
    method, order_id, lang = order["method"], order["id"], u["lang"]
    details = order["payment_instructions"]
    if not details and method in ("qr", "card"):
        details = db.setting("qr_photo" if method == "qr" else "card_details")
    media = photo_input(bot, details) if method == "qr" else None
    if not details or (method == "qr" and not media):
        return False
    template = db.setting(f"{method}_text", lang).replace("{order}", str(order_id))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [b(receipt_label(order, lang), f"receipt:{order_id}")],
        [b(db.setting("btn_write_manager", lang), "chat")],
    ])
    if method == "usdt":
        network, address, *memo = details.splitlines()
        network_label, address_label = ("Сеть", "Кошелёк") if lang == "ru" else ("Network", "Wallet")
        destination = f"{network_label}: <b>{html.escape(network)}</b>\n{address_label}: <code>{html.escape(address)}</code>"
        if memo:
            destination += f"\nMemo: <code>{html.escape(memo[0])}</code>"
        text = template.replace("{amount}", shop.order_payment_amount(order)).replace("{details}", destination)
        await bot.send_message(u["id"], text, parse_mode="HTML", reply_markup=keyboard)
    elif method == "qr":
        text = template.replace("{rub}", shop.order_rub(order))
        msg = await bot.send_photo(u["id"], media, caption=text, parse_mode="HTML", reply_markup=keyboard)
        remember_photo(bot, details, msg)
    else:
        text = template.replace("{rub}", shop.order_rub(order)).replace("{details}", html.escape(details))
        await bot.send_message(u["id"], text, parse_mode="HTML", reply_markup=keyboard)
    db.set_user(u["id"], mode=f"receipt:{order_id}")
    return True
