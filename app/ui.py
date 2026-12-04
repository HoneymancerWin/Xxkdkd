"""Экраны каталога: текст, фото и кнопки берутся из базы. Фото — файлы на диске, у каждого бота свой file_id."""
import html
import re

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup,
                           InputMediaAnimation, InputMediaPhoto, KeyboardButton, Message, ReplyKeyboardMarkup, WebAppInfo)

from . import db, reviews, season, shop
from .descriptions import DESCRIPTIONS
from .config import BASE, DATA, WEB_APP_URL

PAGE_SIZE = 8
EMOJI_BUTTONS = {
    "shop": "Открыть магазин", "profile": "Профиль", "orders": "Мои заказы",
    "manager": "Написать менеджеру", "qr": "Оплатить по QR", "card": "Получить реквизиты",
    "back": "Назад", "home": "В главное меню",
}
_file_ids: dict[tuple[int, str], str] = {}  # (бот, медиа) → file_id: у каждого бота свои


def photo_path(value: str):
    if value.startswith("asset:"):
        return BASE / "assets" / value[6:]
    if value.startswith("file:"):
        return DATA / "photos" / value[5:]
    return None


def review_photo_ref() -> str:
    value = db.setting("review_photo")
    path = photo_path(value)
    return value if path and path.is_file() else "asset:review-screenshot.png"


def photo_input(bot: Bot, value: str):
    cached = _file_ids.get((bot.id, value))
    if cached:
        return cached
    path = photo_path(value)
    return FSInputFile(path) if path and path.exists() else None


def remember_photo(bot: Bot, value: str, msg: Message | bool) -> None:
    if isinstance(msg, Message) and msg.photo:
        _file_ids[(bot.id, value)] = msg.photo[-1].file_id


def remember_media(bot: Bot, value: str, msg: Message | bool) -> None:
    if isinstance(msg, Message) and msg.animation:
        _file_ids[(bot.id, value)] = msg.animation.file_id
    else:
        remember_photo(bot, value, msg)


def b(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def icon_text(text: str, emoji_id: str) -> str:
    return re.sub(r"^[^\w]+\s+", "", text) if emoji_id else text


def configured_button(key: str, text: str, **action) -> InlineKeyboardButton:
    emoji_id = db.setting(f"button_emoji_{key}")
    return InlineKeyboardButton(text=icon_text(text, emoji_id), icon_custom_emoji_id=emoji_id or None, **action)


def main_keyboard(lang: str) -> ReplyKeyboardMarkup:
    s = lambda key: KeyboardButton(text=db.setting(key, lang))
    return ReplyKeyboardMarkup(keyboard=[[s("btn_catalog"), s("btn_orders")], [s("btn_profile"), s("btn_manager")]],
                               resize_keyboard=True)


def rows(buttons: list[InlineKeyboardButton], cols: int) -> list[list[InlineKeyboardButton]]:
    cols = max(1, cols)
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


def child_button(child: dict, lang: str, *, primary: bool = False, label: str | None = None) -> InlineKeyboardButton:
    label = label or db.tr(child["label"], lang) or "…"
    emoji_id = child["emoji_id"]
    label = icon_text(label, emoji_id)
    if child["kind"] == "tariff":
        label = f"{label} · {shop.price_label(child['price'])}"
    action = ({"url": child["url"]} if child["kind"] != "tariff" and child["url"] and not db.children(child["id"])
              else {"callback_data": f"n:{child['id']}"})
    return InlineKeyboardButton(text=label, icon_custom_emoji_id=emoji_id or None,
                                style="primary" if primary else None, **action)


MAIN_MENU_ROWS = (("claude", "codex"), ("all",), ("reviews", "faq"), ("lang", "manager"))
MAIN_MENU_LABELS = {
    "❗️ Вопросы и гарантии": "❗️ Вопросы",
    "❗️ FAQ & guarantees": "❗️ FAQ",
    "🌐 Change language": "🌐 Language",
    "👨‍💼 Помощь менеджера": "👨‍💼 Менеджер",
    "👨‍💼 Manager help": "👨‍💼 Manager",
}


def main_menu_role(child: dict) -> str:
    kind = child["kind"]
    label = re.sub(r"^[^\w]+", "", db.tr(child["label"], "ru")).strip().casefold()
    if kind == "menu":
        if "вопрос" in label:
            return "faq"
        for brand in ("claude", "codex"):
            if label == brand or child["photo"] == f"asset:{brand}.jpg":
                return brand
    if kind == "text" and "отзыв" in label:
        return "reviews"
    return kind


def main_menu_rows(children: list[dict], lang: str, cols: int) -> list[list[InlineKeyboardButton]]:
    roles = {role for row in MAIN_MENU_ROWS for role in row}
    known = {}
    extra = []
    for child in children:
        role = main_menu_role(child)
        if role in roles and role not in known:
            label = db.tr(child["label"], lang)
            known[role] = child_button(child, lang, primary=role in ("claude", "codex"), label=MAIN_MENU_LABELS.get(label))
        else:
            extra.append(child_button(child, lang))
    menu = [[known[role] for role in row if role in known] for row in MAIN_MENU_ROWS]
    return [row for row in menu if row] + rows(extra, cols)


def nav(n: dict, lang: str) -> list[list[InlineKeyboardButton]]:
    """Назад и «В главное меню»; у разделов первого уровня — «Все разделы»."""
    if not n["parent_id"]:
        return []
    parent = db.node(n["parent_id"])
    if not parent["parent_id"]:
        return [[configured_button("back", db.setting("btn_sections", lang), callback_data=f"n:{parent['id']}")]]
    return [[configured_button("back", db.setting("btn_back", lang), callback_data=f"n:{parent['id']}")],
            [configured_button("home", db.setting("btn_home", lang), callback_data=f"n:{db.root()['id']}")]]


def screen(n: dict, u: dict, page: int = 0, *, private: bool = False) -> tuple[str, str, InlineKeyboardMarkup]:
    lang = u["lang"] or "ru"
    text = db.tr(n["text"], lang) or f"<b>{db.tr(n['label'], lang)}</b>"
    kb: list[list[InlineKeyboardButton]] = []
    if n["kind"] == "tariff":
        c = shop.checkout(u, n)
        description = db.tr(DESCRIPTIONS.get(db.tr(n["label"], "ru")), lang)
        if not db.tr(n["text"], lang) and description:
            text += f"\n\n{description}"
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
            kb += [[configured_button(m, db.setting(f"btn_pay_{m}", lang), callback_data=f"pay:{m}:{n['id']}")]
                   for m in methods]
        kb.append([configured_button("manager", db.setting("btn_write_manager", lang), callback_data="chat")])
        extra = [b(db.setting("btn_promo", lang), f"promo:{n['id']}")]
        if u["bonus"] > 0:
            extra.append(b(db.setting("btn_bonus_off" if u["use_bonus"] else "btn_bonus_on", lang) +
                           f" ({shop.usd(u['bonus'])})", f"bonus:{n['id']}"))
        kb.append(extra)
    elif n["kind"] == "text" and n["parent_id"] == db.root()["id"] and "отзыв" in db.tr(n["label"], "ru").casefold():
        return review_page(n, lang, page)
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
            arrows.append(configured_button("back", db.setting("btn_back", lang),
                                            callback_data=f"all:{n['id']}:{page - 1}"))
        if page < pages - 1:
            arrows.append(b(db.setting("btn_next", lang), f"all:{n['id']}:{page + 1}"))
        if arrows:
            kb.append(arrows)
        kb.append([configured_button("home", db.setting("btn_home", lang), callback_data=f"n:{db.root()['id']}")])
        return text, db.inherited_photo(n), InlineKeyboardMarkup(inline_keyboard=kb)
    elif n["kind"] == "lang":
        text = db.tr(n["text"], lang) or db.setting("lang_choose", lang)
        kb.append([b("🇷🇺 Русский", "lang:ru"), b("🇬🇧 English", "lang:en")])
    elif n["kind"] == "manager":
        text = db.tr(n["text"], lang) or db.setting("chat_start", lang)
        kb.append([b(db.setting("btn_end_chat", lang), "endchat")])
    else:
        kids = db.children(n["id"])
        winter = season.winter_caption(lang) if not n["parent_id"] else ""
        if winter:
            text += f"\n\n{winter}"
        if any(k["kind"] == "tariff" for k in kids) and (promo := shop.promo_line(lang)):
            text += f"\n\n{promo}"
        if not n["parent_id"] and private and WEB_APP_URL:
            title = "🛍 Открыть магазин" if lang == "ru" else "🛍 Open shop"
            kb.append([configured_button("shop", title, web_app=WebAppInfo(url=WEB_APP_URL))])
        if private and not n["parent_id"]:
            kb += main_menu_rows(kids, lang, n["cols"])
        elif n["parent_id"]:
            kb += rows([child_button(c, lang) for c in kids], n["cols"])
        else:
            group = []
            for child in kids:
                brand = child["photo"] in ("asset:claude.jpg", "asset:codex.jpg")
                button = child_button(child, lang, primary=bool(winter and brand))
                if child["kind"] == "all":
                    kb += rows(group, n["cols"])
                    kb.append([button])
                    group = []
                else:
                    group.append(button)
            kb += rows(group, n["cols"])
        if not n["parent_id"] and private:
            kb.append([configured_button("profile", db.setting("btn_profile", lang), callback_data="profile"),
                       configured_button("orders", db.setting("btn_orders", lang), callback_data="orders")])
    kb += nav(n, lang)
    photo = db.inherited_photo(n)
    if not n["parent_id"] and photo == "asset:catalog.jpg" and photo_path("asset:main-menu.mp4").is_file():
        photo = "asset:main-menu.mp4"
    if photo == "asset:catalog.jpg" and season.winter_days() is not None:
        section = n
        while section["parent_id"] and section["parent_id"] != db.root()["id"]:
            section = db.node(section["parent_id"])
        if section["kind"] == "menu" and "вопрос" in db.tr(section["label"], "ru").casefold():
            photo = "asset:faq-winter.jpg"
    return text, photo, InlineKeyboardMarkup(inline_keyboard=kb)


def review_page(n: dict, lang: str, page: int) -> tuple[str, str, InlineKeyboardMarkup]:
    published = reviews.published()
    size = 4
    pages = (len(published) + size - 1) // size
    page = min(max(page, 0), pages - 1)
    rating = sum(review["stars"] for review in published) / len(published)
    ru = lang == "ru"
    title = "Отзывы клиентов" if ru else "Customer reviews"
    total = f"★ {rating:.1f}/5 · {'отзывов' if ru else 'reviews'}: {len(published)}"
    text = [f"⭐️ <b>{title}</b>\n{total}"]
    intro = db.tr(n["text"], lang)
    if intro and intro not in ("⭐️ <b>Отзывы</b>\n\nЗдесь будут отзывы наших клиентов.", "⭐️ <b>Reviews</b>\n\nCustomer reviews."):
        text.append(intro if len(intro) <= 800 else html.escape(re.sub(r"<[^>]*>", "", intro)[:800]))
    entries = published[page * size:(page + 1) * size]
    for review in entries:
        date = ".".join(reversed(review["date"].split("-")))
        archive = " · 💬" if "archive" in review else ""
        text.append(f"{'★' * review['stars']}{archive} · {date}\n«{html.escape(review['text'])}»")
    if any("archive" in review for review in entries):
        text.append("💬 — отзыв из переписки с клиентом (сделка вне бота)" if ru else "💬 — from a customer conversation outside this bot")
    text.append(f"{'Стр.' if ru else 'Page'} {page + 1}/{pages}")
    arrows = []
    if page:
        arrows.append(b(db.setting("btn_back", lang), f"reviews:{n['id']}:{page - 1}"))
    if page + 1 < pages:
        arrows.append(b(db.setting("btn_next", lang), f"reviews:{n['id']}:{page + 1}"))
    kb = [arrows] if arrows else []
    if any(review.get("screenshot") for review in entries):
        kb.append([b("📷 Скриншот: ★★★★★ · 01.12.2026" if ru else "📷 Screenshot: ★★★★★ · 01.12.2026", "reviewphoto")])
    kb.append([b("✍️ Оставить отзыв" if ru else "✍️ Leave a review", "feedback")])
    kb.extend(nav(n, lang))
    return "\n\n".join(text), "", InlineKeyboardMarkup(inline_keyboard=kb)


async def apply_markup(action, kb: InlineKeyboardMarkup | None):
    try:
        return await action(kb)
    except TelegramBadRequest as exc:
        if not kb or not any(button.icon_custom_emoji_id for row in kb.inline_keyboard for button in row):
            raise
        if "not modified" in str(exc):
            raise
        plain = [[button.model_copy(update={"icon_custom_emoji_id": None}) for button in row]
                 for row in kb.inline_keyboard]
        return await action(InlineKeyboardMarkup(inline_keyboard=plain))


async def send(bot: Bot, chat_id: int, text: str, photo: str, kb: InlineKeyboardMarkup | None) -> None:
    async def post(markup):
        media = photo_input(bot, photo) if photo else None
        if media:
            send_media = bot.send_animation if photo.lower().endswith((".mp4", ".gif")) else bot.send_photo
            msg = await send_media(chat_id, media, caption=text[:1024], reply_markup=markup, parse_mode="HTML")
            remember_media(bot, photo, msg)
        else:
            await bot.send_message(chat_id, text, reply_markup=markup, parse_mode="HTML")

    await apply_markup(post, kb)


async def show(target: Message | CallbackQuery, text: str, photo: str, kb: InlineKeyboardMarkup) -> None:
    """Новое сообщение из нижней панели или замена текущего из кнопок."""
    bot = target.bot
    if isinstance(target, Message):
        await send(bot, target.chat.id, text, photo, kb)
        return
    msg = target.message
    media = photo_input(bot, photo) if photo else None
    old_media = bool(msg.photo or msg.animation)
    async def edit(markup):
        if media and old_media:
            media_type = InputMediaAnimation if photo.lower().endswith((".mp4", ".gif")) else InputMediaPhoto
            new = await msg.edit_media(media_type(media=media, caption=text[:1024], parse_mode="HTML"), reply_markup=markup)
            remember_media(bot, photo, new)
        elif not media and not old_media:
            await msg.edit_text(text, reply_markup=markup, parse_mode="HTML")
        else:
            await send(bot, msg.chat.id, text, photo, markup)
            await msg.delete()

    try:
        if bool(media) != old_media:
            await edit(kb)
        else:
            await apply_markup(edit, kb)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            raise
