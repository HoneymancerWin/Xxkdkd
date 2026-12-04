"""Админка в боте: /admin. Меню каталога, тексты, цены и акция, промокоды, QR для оплаты, заказы, ответы в чат поддержки."""
import html
import logging
import re
import uuid

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from . import db, shop, user
from .config import ADMIN_IDS, DATA
from .ui import EMOJI_BUTTONS, b, photo_path, show

router = Router()
log = logging.getLogger(__name__)
router.message.filter(F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))

KINDS = {"menu": "📁 Меню", "tariff": "💰 Товар", "text": "📄 Текст", "all": "🛍 Весь каталог",
         "lang": "🌐 Смена языка", "manager": "👨‍💼 Чат с менеджером"}
TEXTS = {
    "welcome": "Приветствие (/start)", "manager_text": "«Помощь менеджера» ({manager} — ник)",
    "chat_start": "Начало чата с менеджером", "chat_end": "Конец чата", "pay_note": "Текст над кнопками оплаты",
    "qr_text": "Оплата по QR ({order}, {rub})", "card_text": "Перевод по реквизитам ({order}, {rub}, {details})",
    "receipt_sent": "Чек получен", "paid_text": "Оплата получена ({order})",
    "rejected_text": "Оплата отклонена ({order})", "orders_empty": "Нет заказов",
    "btn_catalog": "Кнопка: Каталог", "btn_orders": "Кнопка: Мои заказы", "btn_profile": "Кнопка: Профиль",
    "btn_manager": "Кнопка: Помощь менеджера", "btn_back": "Кнопка: Назад", "btn_next": "Кнопка: Далее",
    "btn_home": "Кнопка: В главное меню", "btn_sections": "Кнопка: Все разделы",
    "btn_pay_card": "Кнопка: Получить реквизиты", "btn_pay_qr": "Кнопка: QR", "btn_receipt": "Кнопка: Отправить чек",
    "btn_write_manager": "Кнопка: Написать менеджеру", "btn_promo": "Кнопка: промокод", "btn_chat": "Кнопка: чат в боте",
    "btn_end_chat": "Кнопка: Завершить диалог", "btn_share": "Кнопка: Поделиться",
}
NUMBERS = {
    "promo_percent": "Акция, % скидки (0 — без акции)", "promo_until": "Акция до (текст, напр. 30.11 в 23:59)",
    "rate": "Курс: рублей за $1", "ref_percent": "Рефералка, % бонусами", "manager_username": "Ник менеджера (@username)",
}
PROMPTS = {
    "label": "Пришлите новое название кнопки.",
    "text": "Пришлите новый текст. Форматирование (жирный, курсив, ссылки) сохранится.",
    "photo": "Пришлите фото. «-» — без фото, «0» — как у раздела выше.",
    "url": "Пришлите ссылку (https://… или t.me/…): кнопка будет сразу открывать её. Убрать — «-».",
    "price": "Пришлите цену в долларах до скидки, например 30 или 112.5. Рубли посчитаются по курсу.",
    "new": "Пришлите название новой кнопки.",
    "setting": "Пришлите новое значение.",
    "qr": "Пришлите картинку QR-кода для оплаты по СБП. «-» — отключить оплату по QR.",
    "promo_add": "Пришлите промокод и скидку через пробел, например: SALE20 20",
    "emoji": "Пришлите одно премиум-эмодзи из Telegram или его числовой ID. «-» — вернуть обычную кнопку.",
}


class Input(StatesGroup):
    waiting = State()


def lang_of(user_id: int) -> str:
    return db.user_lang(user_id)


def home_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [b("🗂 Меню каталога", f"ad:n:{db.root()['id']}")],
        [b("💲 Цены, акция, рефералка", "ad:nums"), b("🏷 Промокоды", "ad:promos")],
        [b("📝 Кнопки и тексты", "ad:texts"), b("📷 QR для оплаты", "ad:qr")],
        [b("💳 Реквизиты для оплаты", "ad:card")],
        [b("💳 Заявки на оплату", "ad:payment_requests")],
        [b("✨ Премиум-эмодзи", "ad:emojis")],
        [b("📦 Заказы", "ad:orders"), b("⭐️ Отзывы на проверке", "ad:feedback")],
        [b("🖼 Фото отзыва", "ad:review_photo")],
        [b(f"🌐 Язык редактирования: {lang.upper()} (сменить)", "ad:lang")],
    ])


def node_view(n: dict, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    kids = db.children(n["id"])
    preview = html.escape(re.sub(r"<[^>]+>", "", db.tr(n["text"], lang))[:300]) or "—"
    photo = {"": "как у раздела выше", "none": "нет"}.get(n["photo"], "своё")
    info = (f"<b>{html.escape(db.tr(n['label'], lang))}</b>   {KINDS.get(n['kind'], n['kind'])}\n"
            f"Язык: {lang.upper()}\n\n<b>Текст:</b>\n{preview}\n\nФото: {photo}"
            + (f" · Ссылка: {html.escape(n['url'])}" if n["url"] else "")
            + (f"\nЦена: {shop.usd(n['price'])} → {shop.price_label(n['price'])}" if n["kind"] == "tariff" else "")
            + (f"\nКнопок внутри: {len(kids)} · Колонок: {n['cols']}" if n["kind"] == "menu" else ""))
    kb = [[b(f"{'📁' if k['kind'] == 'menu' else '▫️'} {db.tr(k['label'], lang)}", f"ad:n:{k['id']}")] for k in kids]
    kb.append([b("✏️ Название", f"ad:label:{n['id']}"), b("📝 Текст", f"ad:text:{n['id']}")])
    kb.append([b("🖼 Фото", f"ad:photo:{n['id']}"), b("🔗 Ссылка", f"ad:url:{n['id']}")])
    if n["parent_id"]:
        kb.append([b("✨ Премиум-эмодзи" + (" ✓" if n["emoji_id"] else ""), f"ad:emoji:{n['id']}")])
    if n["kind"] == "tariff":
        kb.append([b("💲 Цена", f"ad:price:{n['id']}")])
    if n["kind"] == "menu":
        kb.append([b("➕ Добавить кнопку", f"ad:add:{n['id']}"), b(f"Колонки: {n['cols']}", f"ad:cols:{n['id']}")])
    if n["parent_id"]:
        kb.append([b("⬆️ Выше", f"ad:up:{n['id']}"), b("🗑 Удалить", f"ad:del:{n['id']}")])
    kb.append([b("👁 Как у клиента", f"n:{n['id']}"), b("« Назад", f"ad:n:{n['parent_id']}" if n["parent_id"] else "ad:home")])
    return info, InlineKeyboardMarkup(inline_keyboard=kb)


async def edit(c: CallbackQuery, text: str, kb: InlineKeyboardMarkup) -> None:
    if c.message.photo:
        await c.message.delete()
        await c.message.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await show(c, text, "", kb)


async def ask(c: CallbackQuery, state: FSMContext, field: str, prompt: str, **data) -> None:
    await state.set_state(Input.waiting)
    await state.update_data(field=field, **data)
    await c.answer()
    await c.message.answer(prompt + "\nОтмена — /cancel", parse_mode="HTML")


# ---------- главное ----------

@router.message(Command("admin"))
async def admin_home(m: Message, state: FSMContext) -> None:
    await state.clear()
    db.ensure_user(m.from_user)
    await m.answer("<b>Админка</b>\n\nЗдесь меняются все кнопки, тексты, фото, цены и оплата. Отмена ввода — /cancel",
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
    db.set_user(c.from_user.id, lang=lang)
    await c.answer(f"Теперь редактируете {lang.upper()}")
    await edit(c, "<b>Админка</b>", home_kb(lang))


# ---------- меню каталога ----------

@router.callback_query(F.data.startswith("ad:n:"))
async def cb_node(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    n = db.node(int(c.data[5:]))
    await c.answer()
    if n:
        await edit(c, *node_view(n, lang_of(c.from_user.id)))


@router.callback_query(F.data.regexp(r"^ad:(label|text|photo|url|price|emoji):\d+$"))
async def cb_ask_field(c: CallbackQuery, state: FSMContext) -> None:
    _, field, node_id = c.data.split(":")
    await ask(c, state, field, PROMPTS[field], node=int(node_id))


@router.callback_query(F.data == "ad:emojis")
async def cb_emojis(c: CallbackQuery) -> None:
    buttons = [[b(title + (" ✓" if db.setting(f"button_emoji_{key}") else ""), f"ad:icon:{key}")]
               for key, title in EMOJI_BUTTONS.items()]
    buttons.append([b("« Назад", "ad:home")])
    await c.answer()
    await edit(c, "<b>Премиум-эмодзи</b>\n\nВыберите кнопку.", InlineKeyboardMarkup(inline_keyboard=buttons))


@router.callback_query(F.data.startswith("ad:icon:"))
async def cb_icon(c: CallbackQuery, state: FSMContext) -> None:
    key = c.data.removeprefix("ad:icon:")
    if key not in EMOJI_BUTTONS:
        await c.answer()
        return
    await ask(c, state, "emoji", PROMPTS["emoji"], key=key)


@router.callback_query(F.data.startswith("ad:add:"))
async def cb_add(c: CallbackQuery) -> None:
    parent = int(c.data[7:])
    await c.answer()
    kb = [[b(title, f"ad:new:{parent}:{kind}")] for kind, title in KINDS.items()]
    kb.append([b("« Назад", f"ad:n:{parent}")])
    await edit(c, "Какую кнопку добавить?\n\n📁 Меню — внутри свои кнопки\n💰 Товар — цена и оплата\n"
                  "📄 Текст — экран с текстом (отзывы, ответы на вопросы) или ссылка", InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith("ad:new:"))
async def cb_new(c: CallbackQuery, state: FSMContext) -> None:
    _, _, parent, kind = c.data.split(":")
    await ask(c, state, "new", PROMPTS["new"], node=int(parent), kind=kind)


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
    kids = len(db.children(n["id"]))
    await c.answer()
    await edit(c, f"Удалить «{html.escape(db.tr(n['label'], 'ru'))}»" + (f" и всё внутри ({kids})" if kids else "") + "?",
               InlineKeyboardMarkup(inline_keyboard=[[b("🗑 Да, удалить", f"ad:delok:{n['id']}"), b("Отмена", f"ad:n:{n['id']}")]]))


@router.callback_query(F.data.startswith("ad:delok:"))
async def cb_del_ok(c: CallbackQuery) -> None:
    n = db.node(int(c.data[9:]))
    db.delete_node(n["id"])
    await c.answer("Удалено")
    await edit(c, *node_view(db.node(n["parent_id"]), lang_of(c.from_user.id)))


# ---------- тексты, цифры, QR, промокоды ----------

@router.callback_query(F.data == "ad:texts")
async def cb_texts(c: CallbackQuery) -> None:
    lang = lang_of(c.from_user.id)
    kb = [[b(title, f"ad:set:{key}")] for key, title in TEXTS.items()]
    kb.append([b("« Назад", "ad:home")])
    await c.answer()
    await edit(c, f"<b>Кнопки и тексты</b> (язык {lang.upper()})\nНажмите, чтобы посмотреть и изменить.",
               InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == "ad:nums")
async def cb_nums(c: CallbackQuery) -> None:
    kb = [[b(f"{title}: {db.setting(key) or '—'}", f"ad:set:{key}")] for key, title in NUMBERS.items()]
    kb.append([b("« Назад", "ad:home")])
    await c.answer()
    await edit(c, f"<b>Цены, акция, рефералка</b>\nСейчас товары показываются так: «{shop.price_label(30)}» (для цены $30).",
               InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith("ad:set:"))
async def cb_set(c: CallbackQuery, state: FSMContext) -> None:
    key = c.data[7:]
    title = TEXTS.get(key) or NUMBERS.get(key, key)
    current = html.escape(db.setting(key, lang_of(c.from_user.id))) or "—"
    await ask(c, state, "setting", f"<b>{title}</b>\nСейчас:\n{current}\n\n{PROMPTS['setting']}", key=key)


@router.callback_query(F.data == "ad:qr")
async def cb_qr(c: CallbackQuery, state: FSMContext) -> None:
    await ask(c, state, "qr", ("Оплата по QR сейчас: " + ("✅ включена" if db.setting("qr_photo") else "выключена")
                               + "\n\n" + PROMPTS["qr"]))


@router.callback_query(F.data == "ad:card")
async def cb_card(c: CallbackQuery, state: FSMContext) -> None:
    status = "включена" if db.setting("card_details") else "выключена"
    await ask(c, state, "card", f"Оплата по реквизитам {status}.\n\n"
              "Пришлите реквизиты получателя для перевода одним сообщением. «-» — отключить способ оплаты.")


@router.callback_query(F.data == "ad:promos")
async def cb_promos(c: CallbackQuery) -> None:
    codes = db.q("SELECT * FROM promo_codes ORDER BY code")
    kb = [[b(f"🗑 {p['code']} −{p['percent']:g}% (исп. {p['uses']})", f"ad:pdel:{p['code']}")] for p in codes]
    kb.append([b("➕ Добавить промокод", "ad:padd")])
    kb.append([b("« Назад", "ad:home")])
    await c.answer()
    await edit(c, "<b>Промокоды</b>\nНажмите на промокод, чтобы удалить.", InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == "ad:padd")
async def cb_padd(c: CallbackQuery, state: FSMContext) -> None:
    await ask(c, state, "promo_add", PROMPTS["promo_add"])


@router.callback_query(F.data.startswith("ad:pdel:"))
async def cb_pdel(c: CallbackQuery) -> None:
    db.ex("DELETE FROM promo_codes WHERE code=?", c.data[8:])
    await cb_promos(c)


# ---------- заказы и подтверждение оплаты по QR ----------

@router.callback_query(F.data == "ad:orders")
async def cb_orders(c: CallbackQuery) -> None:
    orders = db.q("SELECT * FROM orders WHERE status!='expired' ORDER BY id DESC LIMIT 15")
    kb = [[b(f"#{o['id']} · {o['title'][:22]} · {shop.usd(o['amount'])} · {o['status']}", f"od:view:{o['id']}")]
          for o in orders]
    kb.append([b("« Назад", "ad:home")])
    await c.answer()
    await edit(c, "<b>Последние заказы</b>" + ("" if orders else "\n\nПока нет заказов."),
               InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == "ad:payment_requests")
async def payment_requests(c: CallbackQuery) -> None:
    orders = db.q("SELECT * FROM orders WHERE status='awaiting_details' AND bot_id=? ORDER BY id LIMIT 15", c.bot.id)
    kb = [[b(f"#{o['id']} · {o['title'][:22]} · {shop.order_payment_amount(o)} · {shop.MANUAL_METHODS[o['method']]}",
             f"od:view:{o['id']}")] for o in orders]
    kb.append([b("« Назад", "ad:home")])
    await c.answer()
    await edit(c, "Заявки на оплату" if orders else "Нет заявок в ожидании выдачи.",
               InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith("od:view:"))
async def cb_order(c: CallbackQuery) -> None:
    o = db.q1("SELECT * FROM orders WHERE id=?", int(c.data[8:]))
    if not o:
        await c.answer("Заказ не найден", show_alert=True)
        return
    await c.answer()
    kb = [[b("✅ Оплачен", f"rc:ok:{o['id']}"), b("❌ Отменить", f"rc:no:{o['id']}")]] \
        if o["status"] in ("pending", "review") else []
    if o["status"] == "awaiting_details":
        if o["bot_id"] == c.bot.id:
            kb.append([b(shop.ISSUE_BUTTONS[o["method"]], f"od:issue:{o['id']}")])
        kb.append([b("❌ Отменить заявку", f"rc:no:{o['id']}")])
    if o["status"] == "pending" and o["bot_id"] == c.bot.id and o["payment_instructions"]:
        kb.append([b("Повторить отправку", f"od:resend:{o['id']}")])
    if o["status"] == "paid":
        kb.append([b("✅ Выполнен", f"od:done:{o['id']}")])
    kb.append([b("« К заказам", "ad:orders")])
    status = "ожидает выдачи" if o["status"] == "awaiting_details" else o["status"]
    method = shop.MANUAL_METHODS.get(o["method"], o["method"])
    amount = shop.order_payment_amount(o)
    if o["method"] != "usdt":
        amount = f"{shop.usd(o['amount'])} ≈ {shop.order_rub(o)} ₽"
    await edit(c, f"<b>Заказ #{o['id']}</b>\n{html.escape(o['title'])}\nСумма: {amount}"
                  + (f" · бонусами {shop.usd(o['bonus_used'])}" if o["bonus_used"] else "")
                  + (f" · промокод {o['promo']}" if o["promo"] else "")
                  + f"\nОплата: {method} · Статус: {status}\nБот: {o['bot']}\nКлиент: {shop.who(o['user_id'])}",
               InlineKeyboardMarkup(inline_keyboard=kb))


ORDER_PAYMENT_PROMPTS = {
    "qr": "Пришлите QR-код СБП как фото.",
    "card": "Пришлите реквизиты одним текстовым сообщением.",
    "usdt": ("Пришлите одним сообщением сеть USDT на первой строке и адрес кошелька на второй. "
             "Если для перевода нужен memo, добавьте его третьей строкой."),
}


@router.callback_query(F.data.regexp(r"^od:issue:\d+$"), F.message.chat.type == "private")
async def ask_for_payment_instructions(c: CallbackQuery, state: FSMContext) -> None:
    order_id = int(c.data.split(":")[-1])
    order = db.q1("SELECT * FROM orders WHERE id=? AND bot_id=? AND status='awaiting_details'", order_id, c.bot.id)
    if not order:
        await c.answer("Заявка уже обработана или принадлежит другому боту.", show_alert=True)
        return
    prompt = ORDER_PAYMENT_PROMPTS[order["method"]]
    await ask(c, state, "order_payment", f"Заказ #{order_id} · {shop.order_payment_amount(order)}\n{prompt}", order_id=order_id)


async def deliver_payment_instructions(m: Message, order: dict) -> None:
    order_id = order["id"]
    try:
        sent = await user.send_transfer_instructions(m.bot, db.user(order["user_id"]), order)
    except (TelegramAPIError, OSError):
        log.warning("Не удалось отправить платёжные данные по заказу #%s", order_id)
        sent = False
    text = (f"✅ Платёжные данные по заказу #{order_id} отправлены клиенту." if sent else
            f"Платёжные данные сохранены для заказа #{order_id}. Клиент может открыть их из вкладки «Заказы».")
    await m.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[b("К заказу", f"od:view:{order_id}")]]))


@router.callback_query(F.data.regexp(r"^od:resend:\d+$"), F.message.chat.type == "private")
async def resend_payment_instructions(c: CallbackQuery) -> None:
    order = db.q1("SELECT * FROM orders WHERE id=? AND bot_id=? AND status='pending' AND payment_instructions!=''",
                 int(c.data.split(":")[-1]), c.bot.id)
    if not order:
        await c.answer("Заказ уже обработан или принадлежит другому боту.", show_alert=True)
        return
    await c.answer()
    await deliver_payment_instructions(c.message, order)


async def save_order_payment(m: Message, state: FSMContext, order_id: int) -> None:
    order = db.q1("SELECT * FROM orders WHERE id=? AND bot_id=? AND status='awaiting_details'", order_id, m.bot.id)
    if not order:
        await state.clear()
        await m.answer("Заявка уже обработана или принадлежит другому боту.")
        return
    is_qr = order["method"] == "qr"
    if is_qr:
        if not m.photo:
            await m.answer("Пришлите QR-код как фото.")
            return
        details = await save_photo(m)
    elif order["method"] == "usdt":
        lines = [line.strip() for line in (m.text or "").strip().splitlines()]
        if (len(lines) not in (2, 3) or not 1 <= len(lines[0]) <= 80
                or not re.fullmatch(r"[-a-zA-Z0-9_:+/=]{16,160}", lines[1])
                or (len(lines) == 3 and not 1 <= len(lines[2]) <= 128)):
            await m.answer(ORDER_PAYMENT_PROMPTS["usdt"])
            return
        details = "\n".join(lines)
    else:
        details = (m.text or "").strip()
        if not 1 <= len(details) <= 2000 or details == "-":
            await m.answer("Пришлите реквизиты текстом до 2000 символов.")
            return
    saved = db.ex("UPDATE orders SET status='pending', payment_instructions=? WHERE id=? AND status='awaiting_details'",
                  details, order_id).rowcount
    if not saved:
        if is_qr:
            photo_path(details).unlink(missing_ok=True)
        await state.clear()
        await m.answer("Заявка уже обработана.")
        return
    await state.clear()
    order = db.q1("SELECT * FROM orders WHERE id=?", order_id)
    if order["status"] == "pending":
        await deliver_payment_instructions(m, order)


@router.callback_query(F.data.startswith("rc:"))
async def cb_receipt(c: CallbackQuery) -> None:
    _, action, order_id = c.data.split(":")
    o = db.q1("SELECT * FROM orders WHERE id=?", int(order_id))
    if not o:
        await c.answer("Заказ не найден", show_alert=True)
        return
    if action == "ok":
        ok = await shop.mark_paid(c.bot, o["id"])
        await c.answer("Оплата подтверждена" if ok else "Заказ уже обработан")
    elif action == "no":
        if not db.ex("UPDATE orders SET status='cancelled' WHERE id=? AND status IN ('awaiting_details','pending','review')",
                     o["id"]).rowcount:
            await c.answer("Заказ уже обработан")
            return
        await c.answer("Отклонено")
        try:
            await c.bot.send_message(o["user_id"], db.setting("rejected_text", db.user_lang(o["user_id"]))
                                     .replace("{order}", str(o["id"])))
        except Exception:
            pass
    else:
        await c.answer()
        return
    await c.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data.startswith("od:done:"))
async def cb_done(c: CallbackQuery) -> None:
    db.ex("UPDATE orders SET status='done' WHERE id=?", int(c.data[8:]))
    await c.answer("Отмечен выполненным")
    await c.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data == "ad:feedback")
async def pending_feedback(c: CallbackQuery) -> None:
    await c.answer()
    pending = db.q("SELECT id, order_id, text FROM feedback WHERE status='pending' ORDER BY id LIMIT 15")
    kb = [[b(f"#{entry['order_id']} · {entry['text'][:40]}", f"ad:feedback:{entry['id']}")] for entry in pending]
    kb.append([b("« Назад", "ad:home")])
    await edit(c, "Отзывы на проверке" if pending else "Нет отзывов на проверке", InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == "ad:review_photo", F.message.chat.type == "private")
async def ask_review_photo(c: CallbackQuery, state: FSMContext) -> None:
    await ask(c, state, "review_photo",
              "Пришлите скриншот отзыва фото или файлом PNG/JPG до 10 МБ. Для исходного качества отправьте как файл.")


async def save_review_photo(m: Message, state: FSMContext, back: InlineKeyboardMarkup) -> None:
    upload = m.photo[-1] if m.photo else m.document
    limit = 10 * 1024 * 1024
    if not upload or (upload.file_size or 0) > limit:
        await m.answer("Пришлите фото или файл PNG/JPG до 10 МБ.")
        return
    try:
        stream = await m.bot.download(upload)
        image_bytes = stream.read(limit + 1)
        if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            extension = ".png"
        elif image_bytes.startswith(b"\xff\xd8\xff"):
            extension = ".jpg"
        else:
            await m.answer("Поддерживаются PNG и JPG.")
            return
        if len(image_bytes) > limit:
            await m.answer("Файл должен быть до 10 МБ.")
            return
        folder = DATA / "photos"
        folder.mkdir(exist_ok=True)
        name = f"review-{uuid.uuid4().hex}{extension}"
        (folder / name).write_bytes(image_bytes)
    except (OSError, TelegramAPIError):
        log.warning("Не удалось сохранить фото отзыва")
        await m.answer("Не удалось сохранить фото. Попробуйте отправить его ещё раз.")
        return
    db.set_setting("review_photo", "ru", f"file:{name}")
    await state.clear()
    await m.answer("✅ Фото отзыва обновлено в боте и мини-приложении.", reply_markup=back)


@router.callback_query(F.data.regexp(r"^ad:feedback:\d+$"))
async def view_feedback(c: CallbackQuery) -> None:
    review = db.q1("SELECT * FROM feedback WHERE id=? AND status='pending'", int(c.data.split(":")[-1]))
    if not review:
        await pending_feedback(c)
        return
    review_id = review["id"]
    await c.answer()
    await edit(c, f"Заказ #{review['order_id']} · {review['stars']}/5\n\n{html.escape(review['text'])}",
               InlineKeyboardMarkup(inline_keyboard=[
                   [b("Опубликовать", f"fb:published:{review_id}"), b("Отклонить", f"fb:rejected:{review_id}")],
                   [b("« Назад", "ad:feedback")]]))


@router.callback_query(F.data.regexp(r"^fb:(published|rejected):\d+$"))
async def moderate_feedback(c: CallbackQuery) -> None:
    _, status, review_id = c.data.split(":")
    updated = db.ex("UPDATE feedback SET status=? WHERE id=? AND status='pending'", status, int(review_id)).rowcount
    await c.answer(("Отзыв опубликован" if status == "published" else "Отзыв отклонён") if updated else "Отзыв уже обработан")
    await c.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=[[b("К отзывам", "ad:feedback")]]))


# ---------- ввод значений ----------

@router.message(Input.waiting)
async def on_input(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    field, lang = data["field"], lang_of(m.from_user.id)
    value = (m.text or "").strip()
    back_home = InlineKeyboardMarkup(inline_keyboard=[[b("« В админку", "ad:home")]])
    if field == "review_photo":
        await save_review_photo(m, state, back_home)
        return
    if field == "order_payment":
        await save_order_payment(m, state, data["order_id"])
        return
    if field == "emoji":
        ids = [e.custom_emoji_id for e in m.entities or [] if e.type == "custom_emoji" and e.custom_emoji_id]
        if value == "-":
            emoji_id = ""
        elif len(ids) == 1:
            emoji_id = ids[0]
        elif re.fullmatch(r"[0-9]{1,20}", value):
            emoji_id = value
        else:
            await m.answer(PROMPTS["emoji"])
            return
        if "node" in data:
            node_id = data["node"]
            if not db.ex("UPDATE nodes SET emoji_id=? WHERE id=? AND parent_id IS NOT NULL", emoji_id, node_id).rowcount:
                await state.clear()
                await m.answer("Кнопка не найдена.", reply_markup=back_home)
                return
            back = b("« К кнопке каталога", f"ad:n:{node_id}")
        else:
            db.set_setting(f"button_emoji_{data['key']}", "ru", emoji_id)
            back = b("« К премиум-эмодзи", "ad:emojis")
        await state.clear()
        await m.answer("✅ Премиум-эмодзи сохранено" if emoji_id else "✅ Обычная кнопка восстановлена",
                       reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back]]))
        return
    if field == "setting":
        key = data["key"]
        if key in NUMBERS and key not in ("promo_until", "manager_username"):
            try:
                float(value.replace(",", "."))
            except ValueError:
                await m.answer("Нужно число.")
                return
        db.set_setting(key, "ru" if key in NUMBERS else lang, value if key in NUMBERS else m.html_text if m.text else "")
        await state.clear()
        await m.answer("✅ Сохранено", reply_markup=back_home)
        return
    if field == "qr":
        if m.photo:
            db.set_setting("qr_photo", "ru", await save_photo(m))
            await m.answer("✅ QR сохранён, оплата по QR включена", reply_markup=back_home)
        elif value == "-":
            db.set_setting("qr_photo", "ru", "")
            await m.answer("Оплата по QR выключена", reply_markup=back_home)
        else:
            await m.answer("Пришлите картинку или «-».")
            return
        await state.clear()
        return
    if field == "card":
        if not value or len(value) > 2000:
            await m.answer("Пришлите реквизиты текстом до 2000 символов или «-».")
            return
        db.set_setting("card_details", "ru", "" if value == "-" else value)
        await state.clear()
        await m.answer("Оплата по реквизитам выключена" if value == "-" else "✅ Реквизиты сохранены",
                       reply_markup=back_home)
        return
    if field == "promo_add":
        parts = value.upper().split()
        try:
            code, percent = parts[0], float(parts[1].replace(",", ".").rstrip("%"))
        except (IndexError, ValueError):
            await m.answer("Формат: КОД СКИДКА, например SALE20 20")
            return
        db.ex("INSERT OR REPLACE INTO promo_codes(code, percent) VALUES (?, ?)", code, percent)
        await state.clear()
        await m.answer(f"✅ Промокод {code} на −{percent:g}% добавлен",
                       reply_markup=InlineKeyboardMarkup(inline_keyboard=[[b("« К промокодам", "ad:promos")]]))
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
            db.ex("UPDATE nodes SET photo=? WHERE id=?", await save_photo(m), n["id"])
        elif value in ("-", "0"):
            db.ex("UPDATE nodes SET photo=? WHERE id=?", "none" if value == "-" else "", n["id"])
        else:
            await m.answer("Пришлите фото, «-» или «0».")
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
    elif field == "price":
        try:
            price = float(value.replace(",", ".").replace("$", ""))
        except ValueError:
            await m.answer("Нужно число, например 30 или 112.5")
            return
        db.ex("UPDATE nodes SET price=? WHERE id=?", price, n["id"])
    elif field == "url":
        new = "" if value == "-" else value
        if new and not new.startswith("http"):
            new = "https://" + new.lstrip("/")
        db.ex("UPDATE nodes SET url=? WHERE id=?", new, n["id"])
    await state.clear()
    info, kb = node_view(db.node(n["id"]), lang)
    await m.answer("✅ Сохранено\n\n" + info, reply_markup=kb, parse_mode="HTML")


async def save_photo(m: Message) -> str:
    """Фото — файлом на диск: file_id одного бота не работает в другом."""
    folder = DATA / "photos"
    folder.mkdir(exist_ok=True)
    name = f"{uuid.uuid4().hex}.jpg"
    await m.bot.download(m.photo[-1], destination=folder / name)
    return f"file:{name}"


# ---------- ответы клиентам в чате поддержки ----------

@router.message(F.reply_to_message)
async def reply_to_client(m: Message) -> None:
    row = db.q1("SELECT user_id FROM support_map WHERE bot_id=? AND chat_id=? AND msg_id=?",
                m.bot.id, m.chat.id, m.reply_to_message.message_id)
    if not row:
        raise SkipHandler  # обычный реплай — пусть обработает клиентская часть
    try:
        await m.bot.copy_message(row["user_id"], m.chat.id, m.message_id)
        await m.answer("✅ Отправлено клиенту")
    except Exception as e:
        await m.answer(f"Не удалось отправить: {html.escape(str(e))[:200]}")
