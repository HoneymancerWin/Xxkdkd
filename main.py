"""Запуск бота: python main.py"""
import asyncio
import logging

from aiogram import Bot, Dispatcher

from app import admin, db, user
from app.config import BOT_TOKENS


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    db.init()
    bots = [Bot(token) for token in BOT_TOKENS]
    dp = Dispatcher()
    dp.include_router(admin.router)  # раньше клиентского: админ вводит тексты в режиме редактирования
    dp.include_router(user.router)
    await dp.start_polling(*bots)  # все боты в одном процессе, каталог и заказы общие


if __name__ == "__main__":
    asyncio.run(main())
