"""Модуль клавиатур: формирование inline-клавиатур и кнопок."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def quizzes_keyboard(quizzes) -> InlineKeyboardMarkup:
    """Клавиатура выбора активной викторины (кнопка «Начать викторину»)."""
    rows = [
        [InlineKeyboardButton(text=f"▶️ {q['title']}", callback_data=f"quiz:{q['id']}")]
        for q in quizzes
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def options_keyboard(question_id: int, options) -> InlineKeyboardMarkup:
    """Клавиатура вариантов ответа для вопроса закрытого типа."""
    rows = [
        [InlineKeyboardButton(text=o["text"], callback_data=f"ans:{question_id}:{o['id']}")]
        for o in options
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu_keyboard(has_active: bool) -> InlineKeyboardMarkup:
    """Главное меню участника после /start."""
    rows = []
    if has_active:
        rows.append([InlineKeyboardButton(text="🎯 Начать викторину",
                                          callback_data="menu:join")])
    rows.append([InlineKeyboardButton(text="📊 Мой результат",
                                      callback_data="menu:result")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
