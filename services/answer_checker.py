"""Модуль проверки: определяет корректность ответов участника (ФТ-5).

Поддерживаются вопросы с одним правильным вариантом (single_choice)
и краткие текстовые ответы (short_text) с нормализацией строки.
"""
from __future__ import annotations

import re

from database import db


def normalize_text(text: str) -> str:
    """Нормализует текстовый ответ: регистр, пробелы, буква ё, пунктуация по краям."""
    text = text.strip().lower().replace("ё", "е")
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .,!?\"'«»")


def check_single_choice(conn, question_id: int, selected_option_id: int) -> bool:
    """Проверяет, что выбранный вариант помечен как правильный."""
    options = db.get_options(conn, question_id)
    for opt in options:
        if opt["id"] == selected_option_id:
            return bool(opt["is_correct"])
    return False


def check_short_text(conn, question_id: int, answer_text: str) -> bool:
    """Сравнивает нормализованный текст ответа с правильными вариантами."""
    options = db.get_options(conn, question_id)
    normalized = normalize_text(answer_text)
    if not normalized:
        return False
    correct = {normalize_text(o["text"]) for o in options if o["is_correct"]}
    return normalized in correct


def check_answer(conn, question_id: int, *, selected_option_id: int | None = None,
                 answer_text: str | None = None) -> bool:
    """Единая точка проверки ответа по типу вопроса."""
    question = db.get_question(conn, question_id)
    if question is None:
        return False
    if question["type"] == "single_choice":
        if selected_option_id is None:
            return False
        return check_single_choice(conn, question_id, selected_option_id)
    if question["type"] == "short_text":
        if not answer_text:
            return False
        return check_short_text(conn, question_id, answer_text)
    return False
