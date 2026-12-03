"""Telegram Mini App на той же SQLite-базе, что и бот."""
import hashlib
import hmac
import json
import re
import time
from html import unescape
from types import SimpleNamespace
from urllib.parse import parse_qsl

from aiohttp import web
from aiogram import Bot

from . import db, season, shop
from .config import BASE

WEB = BASE / "app" / "web"
INIT_DATA_TTL = 3600


def verify_init_data(raw: str, tokens: dict[int, str]) -> tuple[int, dict]:
    try:
        pairs = parse_qsl(raw, strict_parsing=True)
        values = dict(pairs)
        if len(pairs) != len(values):
            raise ValueError
        signature = values.pop("hash")
        auth_date = int(values["auth_date"])
        age = time.time() - auth_date
        if not -30 <= age <= INIT_DATA_TTL:
            raise ValueError
        message = "\n".join(f"{key}={value}" for key, value in sorted(values.items())).encode()
        for bot_id, token in tokens.items():
            secret = hmac.digest(b"WebAppData", token.encode(), hashlib.sha256)
            expected = hmac.new(secret, message, hashlib.sha256).hexdigest()
            if hmac.compare_digest(expected, signature):
                user = json.loads(values["user"])
                if type(user["id"]) is not int or user["id"] <= 0:
                    raise ValueError
                return bot_id, user
    except (ValueError, KeyError, TypeError):
        pass
    raise web.HTTPUnauthorized(text="Откройте магазин заново из Telegram.")


def plain(text: str) -> str:
    return unescape(re.sub(r"<[^>]*>", "", text))


def catalog_items(lang: str) -> list[dict]:
    items = []

    def walk(node: dict, service: str, category: str) -> None:
        label = db.tr(node["label"], "ru").casefold()
        if node["kind"] == "tariff":
            price = shop.sale_price(node["price"])
            items.append({
                "id": node["id"],
                "name": db.tr(node["label"], lang),
                "description": plain(db.tr(node["text"], lang)),
                "service": service,
                "category": category,
                "usd": price,
                "rub": shop.rub(price),
            })
            return
        if "подписк" in label or "subscription" in label:
            category = "subscriptions"
        elif "готовые аккаунты" in label or "ready accounts" in label:
            category = "accounts"
        for child in db.children(node["id"]):
            walk(child, service, category)

    for section in db.children(db.root()["id"]):
        label = db.tr(section["label"], "ru").casefold()
        if section["kind"] != "menu":
            continue
        service = "codex" if "codex" in label or section["photo"] == "asset:codex.jpg" else "claude"
        walk(section, service, "other")
    return items


def make_app(bots: list[Bot]) -> web.Application:
    tokens = {bot.id: bot.token for bot in bots}
    bots_by_id = {bot.id: bot for bot in bots}

    async def index(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

    async def stylesheet(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / "styles.css", headers={"Cache-Control": "no-cache"})

    async def script(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / "shop.js", headers={"Cache-Control": "no-cache"})

    async def storefront(request: web.Request) -> web.Response:
        raw = request.headers.get("X-Telegram-Init-Data")
        lang = "ru"
        profile = None
        orders = []
        bot_name = None
        if raw:
            bot_id, tg_user = verify_init_data(raw, tokens)
            user = db.ensure_user(SimpleNamespace(id=tg_user["id"], username=tg_user.get("username"),
                                                  first_name=tg_user.get("first_name")))
            lang = user["lang"]
            bot_name = (await bots_by_id[bot_id].me()).username
            invited = db.q1("SELECT COUNT(*) AS n FROM users WHERE referrer=?", user["id"])["n"]
            profile = {"id": user["id"], "name": tg_user.get("first_name", ""), "invited": invited,
                       "bonus": user["bonus"], "ref_percent": db.num("ref_percent", 5),
                       "referral_url": f"https://t.me/{bot_name}?start=ref_{user['id']}"}
            for order in db.q("SELECT * FROM orders WHERE user_id=? AND status!='expired' "
                              "ORDER BY id DESC LIMIT 50", user["id"]):
                orders.append({"id": order["id"], "name": order["title"], "status": order["status"],
                               "created_at": order["created_at"],
                               "amount": f"{shop.order_rub(order)} ₽" if order["method"] in shop.MANUAL_METHODS
                               else shop.usd(order["amount"]),
                               "receipt": order["status"] == "pending" and order["bot_id"] == bot_id
                               and order["method"] in shop.MANUAL_METHODS})
        info = {}
        for node in db.children(db.root()["id"]):
            name = db.tr(node["label"], "ru").casefold()
            if "отзыв" in name:
                info["reviews"] = plain(db.tr(node["text"], lang))
            elif "вопрос" in name:
                info["faq"] = [{"title": db.tr(child["label"], lang), "text": plain(db.tr(child["text"], lang))}
                               for child in db.children(node["id"]) if child["kind"] == "text"]
        return web.json_response({"items": catalog_items(lang), "lang": lang, "profile": profile, "info": info,
                                  "winter_caption": season.winter_caption(lang),
                                  "orders": orders, "bot": bot_name, "payment_methods": shop.pay_methods()},
                                 headers={"Cache-Control": "private, no-store"})

    app = web.Application()
    app.router.add_get("/miniapp/", index)
    app.router.add_get("/miniapp/styles.css", stylesheet)
    app.router.add_get("/miniapp/shop.js", script)
    app.router.add_get("/miniapp/api/storefront", storefront)
    return app
