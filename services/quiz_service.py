"""Модуль викторин: управление жизненным циклом викторины и сессией прохождения.

Реализует последовательную выдачу вопросов (ФТ-3), приём ответов (ФТ-4),
начисление баллов (ФТ-5) и завершение прохождения с фиксацией результата (ФТ-6).
"""
from __future__ import annotations

from dataclasses import dataclass

from database import db
from services import answer_checker


@dataclass
class AnswerOutcome:
    """Итог обработки ответа участника."""
    accepted: bool          # ответ принят (не дубль, корректный формат)
    is_correct: bool        # ответ правильный
    earned: int             # начислено баллов
    next_question: object   # следующий вопрос (Row) или None, если викторина пройдена
    message: str            # текст обратной связи для пользователя


def start_attempt(conn, quiz_id: int) -> object | None:
    """Возвращает первый вопрос викторины или None, если вопросов нет."""
    questions = db.get_questions(conn, quiz_id)
    return questions[0] if questions else None


def get_next_question(conn, participant_id: int, quiz_id: int) -> object | None:
    """Возвращает первый вопрос викторины, на который участник ещё не ответил."""
    answered = {a["question_id"] for a in
                db.get_answers_for_quiz(conn, participant_id, quiz_id)}
    for q in db.get_questions(conn, quiz_id):
        if q["id"] not in answered:
            return q
    return None


def submit_answer(conn, participant_id: int, question_id: int, *,
                  selected_option_id: int | None = None,
                  answer_text: str | None = None) -> AnswerOutcome:
    """Обрабатывает ответ участника: проверка, сохранение, выдача следующего вопроса."""
    question = db.get_question(conn, question_id)
    if question is None:
        return AnswerOutcome(False, False, 0, None, "Вопрос не найден.")

    # Валидация формата (НФТ «Надёжность»: сообщение об ошибке + повторный ввод).
    if question["type"] == "single_choice" and selected_option_id is None:
        return AnswerOutcome(False, False, 0, None,
                             "Выберите один из вариантов с помощью кнопок.")
    if question["type"] == "short_text" and not (answer_text or "").strip():
        return AnswerOutcome(False, False, 0, None,
                             "Не удалось распознать ответ. Отправьте текстовое сообщение.")

    is_correct = answer_checker.check_answer(
        conn, question_id,
        selected_option_id=selected_option_id, answer_text=answer_text,
    )
    saved = db.record_answer(
        conn, participant_id, question_id,
        answer_text=answer_text, selected_option_id=selected_option_id,
        is_correct=is_correct,
    )
    if not saved:
        return AnswerOutcome(False, False, 0, None,
                             "Ответ уже принят. Дождитесь следующего вопроса.")

    earned = question["score"] if is_correct else 0
    quiz_id = question["quiz_id"]
    next_q = get_next_question(conn, participant_id, quiz_id)

    if next_q is None:
        total = finish_attempt(conn, participant_id, quiz_id)
        msg = (f"Ответ принят. Викторина завершена! "
               f"Ваш результат: {total} балл(ов). Команда /result покажет итог.")
    else:
        msg = "Ответ принят." + (" Верно!" if is_correct else "")
    return AnswerOutcome(True, is_correct, earned, next_q, msg)


def finish_attempt(conn, participant_id: int, quiz_id: int) -> int:
    """Суммирует баллы, сохраняет результат и пересчитывает места в рейтинге."""
    answers = db.get_answers_for_quiz(conn, participant_id, quiz_id)
    total = 0
    for a in answers:
        if a["is_correct"]:
            q = db.get_question(conn, a["question_id"])
            total += q["score"]
    db.save_result(conn, quiz_id, participant_id, total)
    db.update_places(conn, quiz_id)
    return total
