"""Запуск бота: python main.py"""
import asyncio
import logging

from aiogram import Bot, Dispatcher

from app import admin, db, user
from app.config import BOT_TOKEN


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    db.init()
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(admin.router)  # раньше клиентского: админ вводит тексты в режиме редактирования
    dp.include_router(user.router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
