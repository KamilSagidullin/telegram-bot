"""Точка входа: запуск бота и подключение маршрутизаторов."""
import asyncio
import logging

from aiogram import BaseMiddleware, Bot, Dispatcher

import config
from database import db
from handlers import admin, organizer, participant


class DbMiddleware(BaseMiddleware):
    """Передаёт соединение с БД в каждый обработчик (аргумент conn)."""

    def __init__(self, conn):
        self.conn = conn

    async def __call__(self, handler, event, data):
        data["conn"] = self.conn
        return await handler(event, data)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if not config.BOT_TOKEN:
        raise SystemExit("Не задан BOT_TOKEN. Укажите токен в переменной окружения.")

    conn = db.get_connection()
    db.init_db(conn)

    bot = Bot(token=config.BOT_TOKEN)
    dp = Dispatcher()
    dp.update.middleware(DbMiddleware(conn))

    # Порядок важен: служебные маршрутизаторы раньше обработчика текста участника.
    dp.include_router(admin.router)
    dp.include_router(organizer.router)
    dp.include_router(participant.router)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
