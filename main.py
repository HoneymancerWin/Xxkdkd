"""Запуск: python main.py — все боты из BOT_TOKENS в одном процессе, каталог и заказы общие."""
import asyncio
import logging

from aiogram import Bot, Dispatcher

from app import admin, db, shop, user
from app.config import BOT_TOKENS


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    db.init()
    bots = [Bot(token) for token in BOT_TOKENS]
    dp = Dispatcher()
    dp.include_router(admin.router)  # раньше клиентского: админ вводит тексты и отвечает в чат поддержки
    dp.include_router(user.router)
    checker = asyncio.create_task(shop.poll_loop({bot.id: bot for bot in bots}))
    try:
        await dp.start_polling(*bots)  # при остановке сервиса возвращается сразу
    finally:
        checker.cancel()  # иначе проверка оплат держала процесс и перезапуск висел полторы минуты


if __name__ == "__main__":
    asyncio.run(main())
