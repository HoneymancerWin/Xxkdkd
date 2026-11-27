"""Показ экранов каталога: текст, фото и кнопки берутся из базы."""
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, KeyboardButton,
                           Message, ReplyKeyboardMarkup)

from . import db


def main_keyboard(lang: str) -> ReplyKeyboardMarkup:
    """Нижняя панель: Каталог, Мои заказы, Профиль, Помощь менеджера."""
    s = lambda key: KeyboardButton(text=db.setting(key, lang))
    return ReplyKeyboardMarkup(keyboard=[[s("btn_catalog"), s("btn_orders")], [s("btn_profile"), s("btn_manager")]],
                               resize_keyboard=True)


def manager_button(lang: str) -> InlineKeyboardButton | None:
    username = db.setting("manager_username").strip().lstrip("@").replace("https://t.me/", "")
    if not username:
        return None
    return InlineKeyboardButton(text=db.setting("btn_manager", lang), url=f"https://t.me/{username}")


def rows(buttons: list[InlineKeyboardButton], cols: int) -> list[list[InlineKeyboardButton]]:
    cols = max(1, cols)
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


def child_button(child: dict, lang: str) -> InlineKeyboardButton:
    label = db.tr(child["label"], lang) or "…"
    if child["url"] and not db.children(child["id"]):
        return InlineKeyboardButton(text=label, url=child["url"])
    return InlineKeyboardButton(text=label, callback_data=f"n:{child['id']}")


def screen(n: dict, lang: str) -> tuple[str, str, InlineKeyboardMarkup]:
    """Текст, фото и кнопки экрана пункта меню."""
    text = db.tr(n["text"], lang) or f"<b>{db.tr(n['label'], lang)}</b>"
    buttons: list[list[InlineKeyboardButton]] = []
    if n["kind"] == "tariff":
        if n["price"]:
            text += f"\n\n💰 <b>{n['price']}</b>"
        buttons.append([InlineKeyboardButton(text=db.setting("btn_buy", lang), callback_data=f"buy:{n['id']}")])
    elif n["kind"] == "all":
        text = db.tr(n["text"], lang) or db.setting("all_text", lang)
        items = [InlineKeyboardButton(text=f"{db.tr(t['label'], lang)}" + (f" — {t['price']}" if t["price"] else ""),
                                      callback_data=f"n:{t['id']}") for t in db.all_tariffs()]
        buttons += rows(items, 1)
    elif n["kind"] == "lang":
        text = db.tr(n["text"], lang) or db.setting("lang_choose", lang)
        buttons.append([InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
                        InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")])
    elif n["kind"] == "manager":
        text = db.tr(n["text"], lang) or db.setting("manager_text", lang)
        if btn := manager_button(lang):
            buttons.append([btn])
    else:
        buttons += rows([child_button(c, lang) for c in db.children(n["id"])], n["cols"])
    if n["parent_id"]:
        buttons.append([InlineKeyboardButton(text=db.setting("btn_back", lang), callback_data=f"n:{n['parent_id']}")])
    return text, n["photo"], InlineKeyboardMarkup(inline_keyboard=buttons)


async def show(target: Message | CallbackQuery, text: str, photo: str, kb: InlineKeyboardMarkup) -> None:
    """Новое сообщение (из нижней панели) или замена текущего (из кнопок), с фото или без."""
    if isinstance(target, Message):
        if photo:
            await target.answer_photo(photo, caption=text[:1024], reply_markup=kb, parse_mode="HTML")
        else:
            await target.answer(text, reply_markup=kb, parse_mode="HTML")
        return
    msg = target.message
    try:
        if photo and msg.photo:
            await msg.edit_media(InputMediaPhoto(media=photo, caption=text[:1024], parse_mode="HTML"), reply_markup=kb)
        elif not photo and not msg.photo:
            await msg.edit_text(text, reply_markup=kb, parse_mode="HTML")
        else:
            await msg.delete()
            await show(msg, text, photo, kb)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            raise
