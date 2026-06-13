"""Обработчики команд администратора: /grant_role (ФТ-8, таблица 11)."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

import config
from database import db
from services import result_service

router = Router(name="admin")


def _is_admin(conn, message: Message) -> bool:
    if message.from_user.id in config.ADMIN_IDS:
        return True
    return result_service.has_role(conn, message.from_user.id, "admin")


@router.message(Command("grant_role"))
async def cmd_grant_role(message: Message, conn) -> None:
    """Назначение роли организатора: /grant_role <telegram_id> [organizer|participant]."""
    if not _is_admin(conn, message):
        await message.answer(result_service.access_denied_message())
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Формат: /grant_role <telegram_id> [organizer|participant]")
        return
    role = parts[2] if len(parts) > 2 else "organizer"
    if role not in ("organizer", "participant", "admin"):
        await message.answer("Допустимые роли: organizer, participant, admin.")
        return
    if db.set_role(conn, int(parts[1]), role):
        await message.answer(f"Пользователю {parts[1]} назначена роль «{role}».")
    else:
        await message.answer("Пользователь не найден. Он должен сначала отправить /start.")
