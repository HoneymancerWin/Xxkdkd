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

from . import db, reviews, season, shop
from .config import ADMIN_IDS, BASE
from .descriptions import DESCRIPTIONS
from .ui import photo_path, review_photo_ref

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
            description = db.tr(node["text"], lang) or db.tr(DESCRIPTIONS.get(db.tr(node["label"], "ru")), lang)
            items.append({
                "id": node["id"],
                "name": db.tr(node["label"], lang),
                "description": plain(description),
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

    def customer(request: web.Request) -> tuple[Bot, dict]:
        bot_id, tg_user = verify_init_data(request.headers.get("X-Telegram-Init-Data", ""), tokens)
        user = db.ensure_user(SimpleNamespace(id=tg_user["id"], username=tg_user.get("username"),
                                              first_name=tg_user.get("first_name")))
        return bots_by_id[bot_id], user

    def serialize_order(order: dict, bot_id: int) -> dict:
        manual = order["method"] in shop.MANUAL_METHODS
        pending = manual and order["status"] == "pending" and order["bot_id"] == bot_id
        return {"id": order["id"], "name": order["title"], "status": order["status"],
                "created_at": order["created_at"], "usd": order["amount"],
                "rub": shop.order_rub(order) if order["method"] in ("qr", "card") else "",
                "method": order["method"], "receipt": pending}

    async def index(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

    async def stylesheet(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / "styles.css", headers={"Cache-Control": "no-cache"})

    async def script(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / "shop.js", headers={"Cache-Control": "no-cache"})

    async def art(request: web.Request) -> web.StreamResponse:
        name = request.match_info["name"]
        if name == "review-screenshot.png":
            return web.FileResponse(photo_path(review_photo_ref()),
                                    headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})
        return web.FileResponse(WEB / "art" / name)

    async def storefront(request: web.Request) -> web.Response:
        raw = request.headers.get("X-Telegram-Init-Data")
        lang = "ru"
        profile = None
        orders = []
        bot_name = None
        totals = None
        if raw:
            bot, user = customer(request)
            lang = user["lang"]
            bot_name = (await bot.me()).username
            invited = db.q1("SELECT COUNT(*) AS n FROM users WHERE referrer=?", user["id"])["n"]
            profile = {"id": user["id"], "name": user["first_name"], "invited": invited,
                       "bonus": user["bonus"], "ref_percent": db.num("ref_percent", 5),
                       "promo": user["promo"], "use_bonus": bool(user["use_bonus"]),
                       "referral_url": f"https://t.me/{bot_name}?start=ref_{user['id']}"}
            orders = [serialize_order(order, bot.id) for order in db.q(
                "SELECT * FROM orders WHERE user_id=? AND status!='expired' ORDER BY id DESC", user["id"])]
            totals = {"count": len(orders), "paid": sum(order["usd"] for order in orders
                                                      if order["status"] in ("paid", "done"))}
        info = {"reviews": reviews.published()}
        for node in db.children(db.root()["id"]):
            name = db.tr(node["label"], "ru").casefold()
            if "отзыв" in name:
                intro = plain(db.tr(node["text"], lang))
                if intro not in ("⭐️ Отзывы\n\nЗдесь будут отзывы наших клиентов.", "⭐️ Reviews\n\nCustomer reviews."):
                    info["reviews_intro"] = intro
            elif "вопрос" in name:
                info["faq"] = []
                for child in db.children(node["id"]):
                    if child["kind"] == "text":
                        title = db.tr(child["label"], lang)
                        answer = plain(db.tr(child["text"], lang))
                        if "\n\n" in answer and title in answer.split("\n\n", 1)[0]:
                            answer = answer.split("\n\n", 1)[1]
                        info["faq"].append({"title": title, "text": answer})
        return web.json_response({"items": catalog_items(lang), "lang": lang, "profile": profile, "info": info,
                                  "winter_caption": season.winter_caption(lang),
                                  "orders": orders, "totals": totals, "bot": bot_name,
                                  "payment_methods": list(shop.MANUAL_METHODS)},
                                 headers={"Cache-Control": "private, no-store"})

    async def checkout(request: web.Request) -> web.Response:
        bot, user = customer(request)
        try:
            data = await request.json()
        except (ValueError, UnicodeError):
            raise web.HTTPBadRequest()
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        node_id, method = data.get("item"), data.get("method")
        promo, use_bonus = data.get("promo", ""), data.get("use_bonus", False)
        if (type(node_id) is not int or not 0 < node_id < 2**63 or not isinstance(method, str)
                or not isinstance(promo, str) or len(promo) > 80 or type(use_bonus) is not bool):
            raise web.HTTPBadRequest()
        creating = request.path.endswith("/orders")
        key = data.get("request_id")
        headers = {"Cache-Control": "private, no-store"}
        if creating:
            if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9-]{36}", key):
                raise web.HTTPBadRequest()
            username = (await bot.me()).username
            if existing := db.q1("SELECT * FROM orders WHERE bot_id=? AND user_id=? AND request_id=?",
                                 bot.id, user["id"], key):
                return web.json_response(serialize_order(existing, bot.id), headers=headers)
        node = db.node(node_id)
        if not node or node["kind"] != "tariff" or method not in shop.MANUAL_METHODS:
            return web.json_response({"error": "unavailable"}, status=409, headers=headers)
        user = db.user(user["id"])
        offer = {**user, "promo": promo.strip().upper(), "use_bonus": use_bonus}
        quote = shop.checkout(offer, node)
        if offer["promo"] and not quote["code"]:
            return web.json_response({"error": "promo_bad"}, status=400, headers=headers)
        rubles = None if method == "usdt" else round(quote["amount"] * db.num("rate", 100))
        total = {"base": shop.sale_price(node["price"]), "usd": quote["amount"], "rub": rubles,
                 "discount": round(shop.sale_price(node["price"]) - quote["price"], 2), "bonus": quote["bonus"]}
        if not creating:
            return web.json_response(total, headers=headers)
        if data.get("expected") != total:
            return web.json_response({"error": "price_changed", "quote": total}, status=409, headers=headers)
        if quote["amount"] > 0 and not ADMIN_IDS:
            return web.json_response({"error": "no_payment_admin"}, status=503, headers=headers)
        order = shop.create_order(bot, offer, node, method, username, request_id=key)
        if order["status"] == "awaiting_details":
            await shop.notify_payment_request(bot, order)
        else:
            await shop.mark_paid(bot, order["id"])
        order = db.q1("SELECT * FROM orders WHERE id=?", order["id"])
        return web.json_response(serialize_order(order, bot.id), status=201, headers=headers)

    app = web.Application()
    app.router.add_get("/miniapp/", index)
    app.router.add_get("/miniapp/styles.css", stylesheet)
    app.router.add_get("/miniapp/shop.js", script)
    app.router.add_get(r"/miniapp/art/{name:service\.png|subscription\.png|review-screenshot\.png|icons\.png}", art)
    app.router.add_get("/miniapp/api/storefront", storefront)
    app.router.add_post("/miniapp/api/quote", checkout)
    app.router.add_post("/miniapp/api/orders", checkout)
    return app
