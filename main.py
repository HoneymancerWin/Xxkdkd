"""Запуск: python main.py — все боты из BOT_TOKENS в одном процессе, каталог и заказы общие."""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.types import MenuButtonWebApp, WebAppInfo
from aiohttp import web

from app import admin, db, miniapp, shop, user
from app.config import BOT_TOKENS, WEB_APP_HOST, WEB_APP_PORT, WEB_APP_URL


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    db.init()
    bots = [Bot(token) for token in BOT_TOKENS]
    dp = Dispatcher()
    dp.include_router(admin.router)  # раньше клиентского: админ вводит тексты и отвечает в чат поддержки
    dp.include_router(user.router)
    runner = None
    checker = None
    try:
        if WEB_APP_URL:
            if not WEB_APP_URL.startswith("https://"):
                raise ValueError("WEB_APP_URL должен начинаться с https://")
            runner = web.AppRunner(miniapp.make_app(bots))
            await runner.setup()
            await web.TCPSite(runner, WEB_APP_HOST, WEB_APP_PORT).start()
            for bot in bots:
                await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
                    text="Магазин", web_app=WebAppInfo(url=WEB_APP_URL)))
        checker = asyncio.create_task(shop.poll_loop({bot.id: bot for bot in bots}))
        await dp.start_polling(*bots, close_bot_session=False)
    finally:
        if checker:
            checker.cancel()
            await asyncio.gather(checker, return_exceptions=True)
        if runner:
            await runner.cleanup()
        await asyncio.gather(*(bot.session.close() for bot in bots))


if __name__ == "__main__":
    asyncio.run(main())
