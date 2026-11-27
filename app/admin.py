"""Админка в боте: /admin. Меню каталога (названия, тексты, фото, цены, кнопки) и тексты нижней панели."""
import html
import re

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from . import db
from .config import ADMIN_IDS
from .ui import show

router = Router()
router.message.filter(F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))

KINDS = {"menu": "📁 Меню", "tariff": "💰 Тариф", "text": "📄 Текст", "all": "📋 Весь каталог",
         "lang": "🌐 Смена языка", "manager": "💬 Менеджер"}
SETTINGS = {
    "btn_catalog": "Кнопка внизу: Каталог", "btn_orders": "Кнопка внизу: Мои заказы",
    "btn_profile": "Кнопка внизу: Профиль", "btn_manager": "Кнопка внизу: Помощь менеджера",
    "btn_back": "Кнопка «Назад»", "btn_buy": "Кнопка «Купить»", "welcome": "Приветствие (/start)",
    "manager_text": "Текст «Помощь менеджера»", "manager_username": "Ник менеджера (@username)",
    "buy_text": "Текст после покупки ({order} — номер)", "orders_empty": "Текст «нет заказов»",
}
PROMPTS = {
    "label": "Пришлите новое название кнопки.",
    "text": "Пришлите новый текст. Форматирование (жирный, курсив, ссылки) сохранится.",
    "photo": "Пришлите фото. Чтобы убрать фото — напишите «-».",
    "url": "Пришлите ссылку (https://… или t.me/…). Кнопка будет сразу открывать её. Убрать — «-».",
    "price": "Пришлите цену, например «1500 ₽». Убрать — «-».",
    "new": "Пришлите название новой кнопки.",
    "setting": "Пришлите новый текст.",
}


class Input(StatesGroup):
    waiting = State()


def b(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def lang_of(user_id: int) -> str:
    return db.user_lang(user_id)


def home_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [b("🗂 Меню каталога", f"ad:n:{db.root()['id']}")],
        [b("⚙️ Кнопки и тексты", "ad:settings")],
        [b("📦 Заказы", "ad:orders")],
        [b(f"🌐 Язык редактирования: {lang.upper()} (сменить)", "ad:lang")],
    ])


def node_view(n: dict, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    kids = db.children(n["id"])
    text_preview = html.escape(re.sub(r"<[^>]+>", "", db.tr(n["text"], lang))[:300]) or "—"
    info = (f"<b>{html.escape(db.tr(n['label'], lang))}</b>   {KINDS.get(n['kind'], n['kind'])}\n"
            f"Язык: {lang.upper()}\n\n<b>Текст:</b>\n{text_preview}\n\n"
            f"Фото: {'есть' if n['photo'] else 'нет'} · Ссылка: {html.escape(n['url']) or 'нет'}"
            + (f" · Цена: {html.escape(n['price']) or '—'}" if n["kind"] == "tariff" else "")
            + (f"\nКнопок внутри: {len(kids)} · Колонок: {n['cols']}" if n["kind"] == "menu" else ""))
    rows = [[b(f"{'📁' if k['kind'] == 'menu' else '▫️'} {db.tr(k['label'], lang)}", f"ad:n:{k['id']}")] for k in kids]
    rows.append([b("✏️ Название", f"ad:label:{n['id']}"), b("📝 Текст", f"ad:text:{n['id']}")])
    rows.append([b("🖼 Фото", f"ad:photo:{n['id']}"), b("🔗 Ссылка", f"ad:url:{n['id']}")])
    if n["kind"] == "tariff":
        rows.append([b("💰 Цена", f"ad:price:{n['id']}")])
    if n["kind"] == "menu":
        rows.append([b("➕ Добавить кнопку", f"ad:add:{n['id']}"), b(f"Колонки: {n['cols']}", f"ad:cols:{n['id']}")])
    if n["parent_id"]:
        rows.append([b("⬆️ Выше", f"ad:up:{n['id']}"), b("🗑 Удалить", f"ad:del:{n['id']}")])
    rows.append([b("👁 Как у клиента", f"n:{n['id']}"),
                 b("« Назад", f"ad:n:{n['parent_id']}" if n["parent_id"] else "ad:home")])
    return info, InlineKeyboardMarkup(inline_keyboard=rows)


async def edit(c: CallbackQuery, text: str, kb: InlineKeyboardMarkup) -> None:
    if c.message.photo:
        await c.message.delete()
        await c.message.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await show(c, text, "", kb)


@router.message(Command("admin"))
async def admin_home(m: Message, state: FSMContext) -> None:
    await state.clear()
    db.ensure_user(m.from_user)
    await m.answer("<b>Админка</b>\n\nЗдесь меняются все кнопки, тексты, фото и цены. Отмена ввода — /cancel",
                   reply_markup=home_kb(lang_of(m.from_user.id)), parse_mode="HTML")


@router.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext) -> None:
    await state.clear()
    await m.answer("Отменено. /admin — админка")


@router.callback_query(F.data == "ad:home")
async def cb_home(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await c.answer()
    await edit(c, "<b>Админка</b>", home_kb(lang_of(c.from_user.id)))


@router.callback_query(F.data == "ad:lang")
async def cb_lang(c: CallbackQuery) -> None:
    lang = "en" if lang_of(c.from_user.id) == "ru" else "ru"
    db.set_lang(c.from_user.id, lang)
    await c.answer(f"Теперь редактируете {lang.upper()}")
    await edit(c, "<b>Админка</b>", home_kb(lang))


@router.callback_query(F.data.startswith("ad:n:"))
async def cb_node(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    n = db.node(int(c.data[5:]))
    await c.answer()
    if n:
        await edit(c, *node_view(n, lang_of(c.from_user.id)))


@router.callback_query(F.data.regexp(r"^ad:(label|text|photo|url|price):\d+$"))
async def cb_ask(c: CallbackQuery, state: FSMContext) -> None:
    _, field, node_id = c.data.split(":")
    await state.set_state(Input.waiting)
    await state.update_data(field=field, node=int(node_id))
    await c.answer()
    await c.message.answer(PROMPTS[field] + "\nОтмена — /cancel")


@router.callback_query(F.data.startswith("ad:add:"))
async def cb_add(c: CallbackQuery) -> None:
    parent = int(c.data[7:])
    await c.answer()
    rows = [[b(title, f"ad:new:{parent}:{kind}")] for kind, title in KINDS.items()]
    rows.append([b("🔗 Кнопка-ссылка (текст пункта не нужен)", f"ad:new:{parent}:text")])
    rows.append([b("« Назад", f"ad:n:{parent}")])
    await edit(c, "Какую кнопку добавить?\n\n📁 Меню — внутри свои кнопки\n💰 Тариф — с ценой и кнопкой «Купить»\n"
                  "📄 Текст — просто экран с текстом (или ссылка)", InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("ad:new:"))
async def cb_new(c: CallbackQuery, state: FSMContext) -> None:
    _, _, parent, kind = c.data.split(":")
    await state.set_state(Input.waiting)
    await state.update_data(field="new", node=int(parent), kind=kind)
    await c.answer()
    await c.message.answer(PROMPTS["new"] + "\nОтмена — /cancel")


@router.callback_query(F.data.startswith("ad:cols:"))
async def cb_cols(c: CallbackQuery) -> None:
    n = db.node(int(c.data[8:]))
    db.ex("UPDATE nodes SET cols=? WHERE id=?", 1 if n["cols"] >= 3 else n["cols"] + 1, n["id"])
    await c.answer()
    await edit(c, *node_view(db.node(n["id"]), lang_of(c.from_user.id)))


@router.callback_query(F.data.startswith("ad:up:"))
async def cb_up(c: CallbackQuery) -> None:
    n = db.node(int(c.data[6:]))
    db.move_up(n["id"])
    await c.answer("Перемещено выше")
    await edit(c, *node_view(db.node(n["parent_id"]), lang_of(c.from_user.id)))


@router.callback_query(F.data.startswith("ad:del:"))
async def cb_del(c: CallbackQuery) -> None:
    n = db.node(int(c.data[7:]))
    await c.answer()
    kids = len(db.children(n["id"]))
    await edit(c, f"Удалить «{html.escape(db.tr(n['label'], 'ru'))}»" + (f" и всё внутри ({kids})" if kids else "") + "?",
               InlineKeyboardMarkup(inline_keyboard=[[b("🗑 Да, удалить", f"ad:delok:{n['id']}"),
                                                      b("Отмена", f"ad:n:{n['id']}")]]))


@router.callback_query(F.data.startswith("ad:delok:"))
async def cb_del_ok(c: CallbackQuery) -> None:
    n = db.node(int(c.data[9:]))
    parent = n["parent_id"]
    db.delete_node(n["id"])
    await c.answer("Удалено")
    await edit(c, *node_view(db.node(parent), lang_of(c.from_user.id)))


@router.callback_query(F.data == "ad:settings")
async def cb_settings(c: CallbackQuery) -> None:
    lang = lang_of(c.from_user.id)
    rows = [[b(f"{title}: {db.setting(key, lang)[:25] or '—'}", f"ad:set:{key}")] for key, title in SETTINGS.items()]
    rows.append([b("« Назад", "ad:home")])
    await c.answer()
    await edit(c, f"<b>Кнопки и тексты</b> (язык {lang.upper()})\nНажмите, чтобы изменить.",
               InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("ad:set:"))
async def cb_set(c: CallbackQuery, state: FSMContext) -> None:
    key = c.data[7:]
    await state.set_state(Input.waiting)
    await state.update_data(field="setting", key=key)
    await c.answer()
    await c.message.answer(f"<b>{SETTINGS[key]}</b>\nСейчас: {html.escape(db.setting(key, lang_of(c.from_user.id))) or '—'}"
                           f"\n\n{PROMPTS['setting']}\nОтмена — /cancel", parse_mode="HTML")


@router.callback_query(F.data == "ad:orders")
async def cb_orders(c: CallbackQuery) -> None:
    orders = db.q("SELECT o.*, u.username, u.first_name FROM orders o LEFT JOIN users u ON u.id=o.user_id "
                  "ORDER BY o.id DESC LIMIT 20")
    lines = [f"#{o['id']} · {html.escape(o['title'])} · {html.escape(o['price'] or '—')} · "
             f"{'@' + o['username'] if o['username'] else html.escape(o['first_name'] or '')} · {o['status']}"
             + (f" · {o['bot']}" if o["bot"] else "")
             for o in orders]
    await c.answer()
    await edit(c, "<b>Последние заказы</b>\n\n" + ("\n".join(lines) or "Пока нет заказов."),
               InlineKeyboardMarkup(inline_keyboard=[[b("« Назад", "ad:home")]]))


@router.message(Input.waiting)
async def on_input(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    field, lang = data["field"], lang_of(m.from_user.id)
    value = (m.text or "").strip()
    if field == "setting":
        db.set_setting(data["key"], lang if data["key"] != "manager_username" else "ru", m.html_text if m.text else "")
        await state.clear()
        await m.answer("✅ Сохранено", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[b("« К текстам", "ad:settings")]]))
        return
    n = db.node(data["node"])
    if field == "new":
        if not value:
            await m.answer("Нужно название текстом.")
            return
        new_id = db.add_node(n["id"], data["kind"], {"ru": value, "en": value})
        await state.clear()
        info, kb = node_view(db.node(new_id), lang)
        await m.answer("✅ Кнопка добавлена\n\n" + info, reply_markup=kb, parse_mode="HTML")
        return
    if field == "photo":
        if m.photo:
            db.ex("UPDATE nodes SET photo=? WHERE id=?", m.photo[-1].file_id, n["id"])
        elif value == "-":
            db.ex("UPDATE nodes SET photo='' WHERE id=?", n["id"])
        else:
            await m.answer("Пришлите фото или «-».")
            return
    elif field == "label":
        if not value:
            await m.answer("Нужно название текстом.")
            return
        db.ex("UPDATE nodes SET label=? WHERE id=?", db.with_lang(n["label"], lang, value), n["id"])
    elif field == "text":
        if not m.text:
            await m.answer("Нужен текст.")
            return
        db.ex("UPDATE nodes SET text=? WHERE id=?", db.with_lang(n["text"], lang, m.html_text), n["id"])
    elif field in ("url", "price"):
        new = "" if value == "-" else value
        if field == "url" and new and not new.startswith("http"):
            new = "https://" + new.lstrip("/")
        db.ex(f"UPDATE nodes SET {field}=? WHERE id=?", new, n["id"])
    await state.clear()
    info, kb = node_view(db.node(n["id"]), lang)
    await m.answer("✅ Сохранено\n\n" + info, reply_markup=kb, parse_mode="HTML")
