"""Настройки приложения: токен бота, параметры базы данных, администраторы."""
import os

# Токен бота, выданный @BotFather. Задаётся переменной окружения BOT_TOKEN.
BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")

# Путь к файлу базы данных SQLite.
DB_PATH: str = os.getenv("DB_PATH", "quiz_bot.db")

# Telegram ID администраторов (через запятую в переменной окружения ADMIN_IDS).
ADMIN_IDS: set[int] = {
    int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}

# Максимальное время ответа бота на действие пользователя, с (НФТ «Производительность»).
RESPONSE_TIME_LIMIT_S: float = 2.0
