"""Модуль результатов: рейтинг, личный итог и отчёт организатора (ФТ-7)."""
from __future__ import annotations

from database import db


def build_report(conn, quiz_id: int) -> str:
    """Формирует текстовый отчёт-рейтинг для организатора (/report)."""
    quiz = db.get_quiz(conn, quiz_id)
    if quiz is None:
        return "Викторина не найдена."
    rows = db.get_results(conn, quiz_id)
    if not rows:
        return f"По викторине «{quiz['title']}» пока нет результатов."
    lines = [f"Результаты викторины «{quiz['title']}»:"]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    for i, r in enumerate(rows, start=1):
        mark = medals.get(i, f"{i}.")
        lines.append(f"{mark} {r['name']} — {r['total_score']} балл(ов)")
    return "\n".join(lines)


def build_personal_result(conn, quiz_id: int, participant_id: int) -> str:
    """Формирует личный итог участника (/result, ФТ-6)."""
    res = db.get_personal_result(conn, quiz_id, participant_id)
    if res is None:
        return "Результат пока не зафиксирован. Завершите прохождение викторины."
    total_participants = len(db.get_results(conn, quiz_id))
    return (f"Ваш результат: {res['total_score']} балл(ов).\n"
            f"Место в рейтинге: {res['place']} из {total_participants}.")


def access_denied_message() -> str:
    """Сообщение об отказе в доступе (ФТ-8)."""
    return "У вас нет прав для выполнения команды."


def has_role(conn, telegram_id: int, *roles: str) -> bool:
    """Проверяет, что у пользователя одна из требуемых ролей (ФТ-8)."""
    p = db.get_participant(conn, telegram_id)
    return p is not None and p["role"] in roles
