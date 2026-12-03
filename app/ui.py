"""Экраны каталога: текст, фото и кнопки берутся из базы. Фото — файлы на диске, у каждого бота свой file_id."""
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto,
                           KeyboardButton, Message, ReplyKeyboardMarkup, WebAppInfo)

from . import db, shop
from .config import BASE, DATA, WEB_APP_URL

PAGE_SIZE = 8
_file_ids: dict[tuple[int, str], str] = {}  # (бот, фото) → file_id: у каждого бота свои


def photo_path(value: str):
    if value.startswith("asset:"):
        return BASE / "assets" / value[6:]
    if value.startswith("file:"):
        return DATA / "photos" / value[5:]
    return None


def photo_input(bot: Bot, value: str):
    cached = _file_ids.get((bot.id, value))
    if cached:
        return cached
    path = photo_path(value)
    return FSInputFile(path) if path and path.exists() else None


def remember_photo(bot: Bot, value: str, msg: Message | bool) -> None:
    if isinstance(msg, Message) and msg.photo:
        _file_ids[(bot.id, value)] = msg.photo[-1].file_id


def b(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def main_keyboard(lang: str) -> ReplyKeyboardMarkup:
    s = lambda key: KeyboardButton(text=db.setting(key, lang))
    return ReplyKeyboardMarkup(keyboard=[[s("btn_catalog"), s("btn_orders")], [s("btn_profile"), s("btn_manager")]],
                               resize_keyboard=True)


def rows(buttons: list[InlineKeyboardButton], cols: int) -> list[list[InlineKeyboardButton]]:
    cols = max(1, cols)
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


def child_button(child: dict, lang: str) -> InlineKeyboardButton:
    label = db.tr(child["label"], lang) or "…"
    if child["kind"] == "tariff":
        return b(f"{label} · {shop.price_label(child['price'])}", f"n:{child['id']}")
    if child["url"] and not db.children(child["id"]):
        return InlineKeyboardButton(text=label, url=child["url"])
    return b(label, f"n:{child['id']}")


def nav(n: dict, lang: str) -> list[list[InlineKeyboardButton]]:
    """Назад и «В главное меню»; у разделов первого уровня — «Все разделы»."""
    if not n["parent_id"]:
        return []
    parent = db.node(n["parent_id"])
    if not parent["parent_id"]:
        return [[b(db.setting("btn_sections", lang), f"n:{parent['id']}")]]
    return [[b(db.setting("btn_back", lang), f"n:{parent['id']}")], [b(db.setting("btn_home", lang), f"n:{db.root()['id']}")]]


def screen(n: dict, u: dict, page: int = 0, *, private: bool = False) -> tuple[str, str, InlineKeyboardMarkup]:
    lang = u["lang"] or "ru"
    text = db.tr(n["text"], lang) or f"<b>{db.tr(n['label'], lang)}</b>"
    kb: list[list[InlineKeyboardButton]] = []
    if n["kind"] == "tariff":
        c = shop.checkout(u, n)
        text = db.tr(n["text"], lang) or f"<b>{db.tr(n['label'], lang)}</b>"
        text += f"\n\n💰 {shop.price_label(n['price'])}"
        if c["code"]:
            text += f"\n🏷 {'Промокод' if lang == 'ru' else 'Promo code'} {c['code']['code']}: −{c['code']['percent']:g}%"
        if c["bonus"]:
            text += f"\n🎁 {'Бонусами' if lang == 'ru' else 'Bonuses'}: −{shop.usd(c['bonus'])}"
        if c["code"] or c["bonus"]:
            text += f"\n<b>{'Итого' if lang == 'ru' else 'Total'}: {shop.usd(c['amount'])} ≈ {shop.rub(c['amount'])} ₽</b>"
        methods = shop.pay_methods()
        if methods:
            text += "\n\n" + db.setting("pay_note", lang)
            kb += [[b(db.setting(f"btn_pay_{m}", lang), f"pay:{m}:{n['id']}")] for m in methods]
        kb.append([b(db.setting("btn_write_manager", lang), "chat")])
        extra = [b(db.setting("btn_promo", lang), f"promo:{n['id']}")]
        if u["bonus"] > 0:
            extra.append(b(db.setting("btn_bonus_off" if u["use_bonus"] else "btn_bonus_on", lang) +
                           f" ({shop.usd(u['bonus'])})", f"bonus:{n['id']}"))
        kb.append(extra)
    elif n["kind"] == "all":
        items = db.all_tariffs()
        pages = max(1, (len(items) + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(max(page, 0), pages - 1)
        if promo := shop.promo_line(lang):
            text += f"\n\n{promo}"
        if pages > 1:
            text += f"\n\n{'Стр.' if lang == 'ru' else 'Page'} {page + 1} / {pages}"
        kb += [[child_button(t, lang)] for t in items[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]]
        arrows = []
        if page > 0:
            arrows.append(b(db.setting("btn_back", lang), f"all:{n['id']}:{page - 1}"))
        if page < pages - 1:
            arrows.append(b(db.setting("btn_next", lang), f"all:{n['id']}:{page + 1}"))
        if arrows:
            kb.append(arrows)
        kb.append([b(db.setting("btn_home", lang), f"n:{db.root()['id']}")])
        return text, db.inherited_photo(n), InlineKeyboardMarkup(inline_keyboard=kb)
    elif n["kind"] == "lang":
        text = db.tr(n["text"], lang) or db.setting("lang_choose", lang)
        kb.append([b("🇷🇺 Русский", "lang:ru"), b("🇬🇧 English", "lang:en")])
    elif n["kind"] == "manager":
        text = db.tr(n["text"], lang) or db.setting("chat_start", lang)
        kb.append([b(db.setting("btn_end_chat", lang), "endchat")])
    else:
        kids = db.children(n["id"])
        if any(k["kind"] == "tariff" for k in kids) and (promo := shop.promo_line(lang)):
            text += f"\n\n{promo}"
        if not n["parent_id"] and private and WEB_APP_URL:
            title = "🛍 Открыть магазин" if lang == "ru" else "🛍 Open shop"
            kb.append([InlineKeyboardButton(text=title, web_app=WebAppInfo(url=WEB_APP_URL))])
        if n["parent_id"]:
            kb += rows([child_button(c, lang) for c in kids], n["cols"])
        else:
            group = []
            for child in kids:
                button = child_button(child, lang)
                if child["kind"] == "all":
                    kb += rows(group, n["cols"])
                    kb.append([button])
                    group = []
                else:
                    group.append(button)
            kb += rows(group, n["cols"])
        if not n["parent_id"] and private:
            kb.append([b(db.setting("btn_profile", lang), "profile"), b(db.setting("btn_orders", lang), "orders")])
    kb += nav(n, lang)
    return text, db.inherited_photo(n), InlineKeyboardMarkup(inline_keyboard=kb)


async def send(bot: Bot, chat_id: int, text: str, photo: str, kb: InlineKeyboardMarkup | None) -> None:
    media = photo_input(bot, photo) if photo else None
    if media:
        msg = await bot.send_photo(chat_id, media, caption=text[:1024], reply_markup=kb, parse_mode="HTML")
        remember_photo(bot, photo, msg)
    else:
        await bot.send_message(chat_id, text, reply_markup=kb, parse_mode="HTML")


async def show(target: Message | CallbackQuery, text: str, photo: str, kb: InlineKeyboardMarkup) -> None:
    """Новое сообщение (из нижней панели) или замена текущего (из кнопок), с фото или без."""
    bot = target.bot
    if isinstance(target, Message):
        await send(bot, target.chat.id, text, photo, kb)
        return
    msg = target.message
    media = photo_input(bot, photo) if photo else None
    try:
        if media and msg.photo:
            new = await msg.edit_media(InputMediaPhoto(media=media, caption=text[:1024], parse_mode="HTML"),
                                       reply_markup=kb)
            remember_photo(bot, photo, new)
        elif not media and not msg.photo:
            await msg.edit_text(text, reply_markup=kb, parse_mode="HTML")
        else:
            await msg.delete()
            await send(bot, msg.chat.id, text, photo, kb)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            raise
