"""Цены, заказы, банковская оплата и проверка ранее выставленных криптосчетов."""
import asyncio
import html
import logging
import os
import time

import httpx
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from . import db
from .config import ADMIN_IDS

log = logging.getLogger("shop")
INVOICE_TTL = 3600


# ---------- цены ----------

def promo_percent() -> float:
    return max(0.0, min(db.num("promo_percent"), 90.0))


def usd(value: float) -> str:
    return f"${value:,.2f}".replace(",", " ")


def rub(value_usd: float) -> str:
    return f"{round(value_usd * db.num('rate', 100)):,}".replace(",", " ")


def order_rub(order: dict) -> str:
    if order["amount_rub"] is None:
        return rub(order["amount"])
    return f"{order['amount_rub']:,}".replace(",", " ")


def order_payment_amount(order: dict) -> str:
    if order["method"] == "usdt":
        return f"{order['amount']:.2f} USDT"
    if order["method"] in MANUAL_METHODS:
        return f"{order_rub(order)} ₽"
    return usd(order["amount"])


def sale_price(base: float) -> float:
    return round(base * (1 - promo_percent() / 100), 2)


def price_label(base: float) -> str:
    """«🔥 $27.00 ≈ 2 700 ₽ (−10%)» при акции, иначе «$30.00 ≈ 3 000 ₽»."""
    p = promo_percent()
    price = sale_price(base)
    text = f"{usd(price)} ≈ {rub(price)} ₽"
    return f"🔥 {text} (−{p:g}%)" if p else text


def promo_line(lang: str) -> str:
    p = promo_percent()
    if not p:
        return ""
    until = db.setting("promo_until").strip()
    word = "Акция" if lang == "ru" else "Sale"
    return f"🔥 {word} −{p:g}%" + (f" · {'до' if lang == 'ru' else 'until'} {until}" if until else "")


def checkout(u: dict, n: dict) -> dict:
    """Итог по товару для пользователя: акция → промокод → бонусы."""
    price = sale_price(n["price"])
    code = db.q1("SELECT * FROM promo_codes WHERE code=?", u["promo"]) if u["promo"] else None
    if code:
        price = round(price * (1 - code["percent"] / 100), 2)
    bonus = 0.0
    if u["use_bonus"]:
        held = db.q1("SELECT COALESCE(SUM(bonus_used), 0) AS total FROM orders WHERE user_id=? "
                     "AND status IN ('awaiting_details', 'pending', 'review')", u["id"])["total"]
        bonus = round(min(max(0, u["bonus"] - held), price), 2)
    return {"price": price, "code": code, "bonus": bonus, "amount": round(price - bonus, 2)}


# ---------- платёжки ----------

class PaymentError(Exception):
    pass


async def _json(resp: httpx.Response, name: str) -> dict:
    try:
        return resp.json()
    except ValueError:
        raise PaymentError(f"{name}: ошибка {resp.status_code}")


class CryptoBot:
    def __init__(self, token: str):
        self.base = "https://pay.crypt.bot/api"
        self.headers = {"Crypto-Pay-API-Token": token}

    async def statuses(self, ids: list[str]) -> dict[str, str]:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await _json(await c.get(f"{self.base}/getInvoices", headers=self.headers,
                                        params={"invoice_ids": ",".join(ids)}), "Crypto Bot")
        return {str(i["invoice_id"]): i["status"] for i in r.get("result", {}).get("items", [])}


class XRocket:
    def __init__(self, token: str):
        self.base = "https://pay.api.xrocket.exchange/api/v1"
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    @staticmethod
    def _items(r: dict) -> list[dict]:
        r = r.get("data", r) if isinstance(r, dict) else {}
        if isinstance(r, list):
            return r
        if "id" in r:
            return [r]
        return r.get("items") or r.get("results") or []

    async def statuses(self, ids: list[str]) -> dict[str, str]:
        """Статус каждого счёта: GET /invoices/{id}, а если так нельзя — последние счета списком."""
        found: dict[str, str] = {}
        async with httpx.AsyncClient(timeout=20) as c:
            for i in ids:
                resp = await c.get(f"{self.base}/invoices/{i}", headers=self.headers)
                if resp.status_code >= 400:
                    log.warning("xRocket GET /invoices/%s: %s %s", i, resp.status_code, resp.text[:300])
                    break
                for item in self._items(resp.json()):
                    found[str(item.get("id"))] = str(item.get("status", "")).lower()
            missing = [i for i in ids if i not in found]
            if missing:
                resp = await c.get(f"{self.base}/invoices", headers=self.headers, params={"limit": 100})
                if resp.status_code >= 400:
                    log.warning("xRocket GET /invoices: %s %s", resp.status_code, resp.text[:300])
                else:
                    for item in self._items(resp.json()):
                        found.setdefault(str(item.get("id")), str(item.get("status", "")).lower())
        return found


PROVIDERS = {}
if os.environ.get("CRYPTOBOT_TOKEN", "").strip():
    PROVIDERS["cryptobot"] = CryptoBot(os.environ["CRYPTOBOT_TOKEN"].strip())
if os.environ.get("XROCKET_TOKEN", "").strip():
    PROVIDERS["xrocket"] = XRocket(os.environ["XROCKET_TOKEN"].strip())


MANUAL_METHODS = {"qr": "QR/СБП", "card": "Перевод по реквизитам", "usdt": "Криптовалюта (USDT)"}
ISSUE_BUTTONS = {"qr": "Выдать QR", "card": "Выдать реквизиты", "usdt": "Выдать кошелёк USDT"}


def pay_methods() -> list[str]:
    return [method for method, setting in (("qr", "qr_photo"), ("card", "card_details"))
            if db.setting(setting).strip()]


# ---------- заказы ----------

def create_order(bot: Bot, u: dict, n: dict, method: str, me_username: str, request_id: str | None = None) -> dict:
    c = checkout(u, n)
    amount_rub = None if method == "usdt" else round(c["amount"] * db.num("rate", 100))
    status = "awaiting_details" if request_id and c["amount"] > 0 else "pending"
    order_id = db.ex("INSERT INTO orders(user_id, node_id, title, base, amount, promo, bonus_used, method, bot_id, bot, "
                     "created_at, amount_rub, request_id, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     u["id"], n["id"], db.tr(n["label"], "ru"),
                     n["price"], c["amount"], c["code"]["code"] if c["code"] else "", c["bonus"], method, bot.id,
                     f"@{me_username}", int(time.time()), amount_rub, request_id, status).lastrowid
    return db.q1("SELECT * FROM orders WHERE id=?", order_id)


def done_kb(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Отметить выполненным",
                                                                       callback_data=f"od:done:{order_id}")]])


async def notify_admins(bot: Bot, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    for admin in ADMIN_IDS:
        try:
            await bot.send_message(admin, text, reply_markup=kb, parse_mode="HTML")
        except Exception as e:
            log.warning("Не удалось уведомить админа %s: %s", admin, e)


async def notify_payment_request(bot: Bot, order: dict) -> None:
    order_id = order["id"]
    method = order["method"]
    await notify_admins(
        bot, f"💳 <b>Заявка на оплату #{order_id}</b>\n\n"
             f"{html.escape(order['title'])} · <b>{order_payment_amount(order)}</b>\n"
             f"Способ: {MANUAL_METHODS[method]}\nКлиент: {who(order['user_id'])}",
        InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=ISSUE_BUTTONS[method], callback_data=f"od:issue:{order_id}"),
            InlineKeyboardButton(text="Открыть заказ", callback_data=f"od:view:{order_id}"),
        ]]),
    )


def who(user_id: int) -> str:
    u = db.user(user_id)
    if not u:
        return str(user_id)
    name = f"@{u['username']}" if u["username"] else (u["first_name"] or "")
    return f"{html.escape(name)} (id <code>{user_id}</code>)"


async def mark_paid(bot: Bot, order_id: int) -> bool:
    """Заказ оплачен: списываем бонусы и промокод, начисляем рефереру, уведомляем всех. Повторно не срабатывает."""
    if not db.ex("UPDATE orders SET status='paid', paid_at=? WHERE id=? AND status IN ('pending','review')",
                 int(time.time()), order_id).rowcount:
        return False
    o = db.q1("SELECT * FROM orders WHERE id=?", order_id)
    u = db.user(o["user_id"])
    if o["bonus_used"]:
        db.ex("UPDATE users SET bonus=MAX(0, bonus-?), use_bonus=0 WHERE id=?", o["bonus_used"], u["id"])
    if o["promo"]:
        db.ex("UPDATE promo_codes SET uses=uses+1 WHERE code=?", o["promo"])
        db.ex("UPDATE users SET promo='' WHERE id=? AND promo=?", u["id"], o["promo"])
    if u["referrer"]:
        reward = round((o["amount"] + o["bonus_used"]) * db.num("ref_percent", 5) / 100, 2)
        if reward > 0:
            db.ex("UPDATE users SET bonus=bonus+? WHERE id=?", reward, u["referrer"])
    lang = u["lang"] or "ru"
    try:
        await bot.send_message(u["id"], db.setting("paid_text", lang).replace("{order}", str(order_id)))
    except Exception as e:
        log.warning("Не удалось уведомить клиента %s: %s", u["id"], e)
    amount = order_payment_amount(o) if o["method"] == "usdt" else usd(o["amount"])
    await notify_admins(bot, f"💰 <b>Оплачен заказ #{order_id}</b> ({o['method']}, бот {o['bot']})\n"
                             f"{html.escape(o['title'])} · {amount}" + (f" + бонусы {usd(o['bonus_used'])}" if o["bonus_used"] else "")
                             + (f" · промокод {html.escape(o['promo'])}" if o["promo"] else "") + f"\nКлиент: {who(u['id'])}",
                        done_kb(order_id))
    return True


async def poll_loop(bots: dict[int, Bot]) -> None:
    """Раз в 15 секунд проверяем неоплаченные счета Crypto Bot / xRocket."""
    while True:
        try:
            pending = db.q("SELECT * FROM orders WHERE status='pending' AND ext_id!='' AND created_at>?",
                           int(time.time()) - INVOICE_TTL * 3)
            for name, prov in PROVIDERS.items():
                orders = [o for o in pending if o["method"] == name]
                if not orders:
                    continue
                statuses = await prov.statuses([o["ext_id"] for o in orders])
                for o in orders:
                    status = statuses.get(o["ext_id"])
                    if status == "paid" and o["bot_id"] in bots:
                        await mark_paid(bots[o["bot_id"]], o["id"])
                    elif status in ("expired", "cancelled"):
                        db.ex("UPDATE orders SET status='expired' WHERE id=? AND status='pending'", o["id"])
        except Exception:
            log.exception("Ошибка проверки оплат")
        await asyncio.sleep(15)
