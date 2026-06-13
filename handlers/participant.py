"""Обработчики команд участника: /start, /result, выбор викторины, ответы."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message

from database import db
from keyboards import inline
from services import quiz_service, result_service

router = Router(name="participant")

# Текущий вопрос short_text для участников, ожидающих текстовый ввод:
# {telegram_id: question_id}
pending_text_question: dict[int, int] = {}


async def send_question(message: Message, conn, question) -> None:
    """Отправляет участнику вопрос с клавиатурой вариантов или запросом текста."""
    header = f"Вопрос {question['order_num']} ({question['score']} балл(ов)):\n{question['text']}"
    if question["type"] == "single_choice":
        options = db.get_options(conn, question["id"])
        await message.answer(header, reply_markup=inline.options_keyboard(
            question["id"], options))
    else:
        pending_text_question[message.chat.id] = question["id"]
        await message.answer(header + "\n\nОтправьте ответ текстовым сообщением.")


@router.message(CommandStart())
async def cmd_start(message: Message, conn) -> None:
    """Регистрация пользователя и вывод доступных действий (ФТ-1, ФТ-2)."""
    user = message.from_user
    db.get_or_create_participant(conn, user.id, user.full_name or str(user.id))
    active = db.get_active_quizzes(conn)
    text = (
        f"Здравствуйте, {user.first_name}! Это бот для проведения викторин.\n\n"
        "Как участвовать: выберите викторину, отвечайте на вопросы с помощью "
        "кнопок или текстом, в конце бот покажет ваш результат."
    )
    if not active:
        text += "\n\nАктивных викторин сейчас нет. Дождитесь запуска от организатора."
    await message.answer(text, reply_markup=inline.main_menu_keyboard(bool(active)))


@router.callback_query(F.data == "menu:join")
async def cb_join(callback: CallbackQuery, conn) -> None:
    """Показывает список активных викторин (ФТ-2)."""
    active = db.get_active_quizzes(conn)
    if not active:
        await callback.message.answer("Активных викторин сейчас нет.")
    else:
        await callback.message.answer(
            "Выберите викторину:", reply_markup=inline.quizzes_keyboard(active))
    await callback.answer()


@router.callback_query(F.data.startswith("quiz:"))
async def cb_select_quiz(callback: CallbackQuery, conn) -> None:
    """Подключение к викторине и выдача первого неотвеченного вопроса (ФТ-3)."""
    quiz_id = int(callback.data.split(":")[1])
    quiz = db.get_quiz(conn, quiz_id)
    if quiz is None or quiz["status"] != "active":
        await callback.answer("Викторина недоступна.", show_alert=True)
        return
    participant = db.get_or_create_participant(
        conn, callback.from_user.id, callback.from_user.full_name)
    question = quiz_service.get_next_question(conn, participant["id"], quiz_id)
    if question is None:
        await callback.message.answer(
            "Вы уже ответили на все вопросы этой викторины. Команда /result покажет итог.")
    else:
        await send_question(callback.message, conn, question)
    await callback.answer()


@router.callback_query(F.data.startswith("ans:"))
async def cb_answer(callback: CallbackQuery, conn) -> None:
    """Приём ответа закрытого типа (ФТ-4, ФТ-5, ФТ-6)."""
    _, question_id, option_id = callback.data.split(":")
    participant = db.get_participant(conn, callback.from_user.id)
    if participant is None:
        await callback.answer("Отправьте /start для регистрации.", show_alert=True)
        return
    outcome = quiz_service.submit_answer(
        conn, participant["id"], int(question_id),
        selected_option_id=int(option_id))
    await callback.message.answer(outcome.message)
    if outcome.accepted and outcome.next_question is not None:
        await send_question(callback.message, conn, outcome.next_question)
    await callback.answer()


@router.message(F.text, ~F.text.startswith("/"))
async def text_answer(message: Message, conn) -> None:
    """Приём краткого текстового ответа (ФТ-4)."""
    question_id = pending_text_question.get(message.chat.id)
    if question_id is None:
        await message.answer("Сейчас бот не ожидает текстового ответа. "
                             "Используйте кнопки или команду /start.")
        return
    participant = db.get_participant(conn, message.from_user.id)
    outcome = quiz_service.submit_answer(
        conn, participant["id"], question_id, answer_text=message.text)
    if outcome.accepted:
        pending_text_question.pop(message.chat.id, None)
    await message.answer(outcome.message)
    if outcome.accepted and outcome.next_question is not None:
        await send_question(message, conn, outcome.next_question)


@router.message(Command("result"))
async def cmd_result(message: Message, conn) -> None:
    """Личный итоговый результат участника (ФТ-6)."""
    participant = db.get_participant(conn, message.from_user.id)
    if participant is None:
        await message.answer("Сначала отправьте /start.")
        return
    finished = conn.execute(
        "SELECT DISTINCT quiz_id FROM result WHERE participant_id = ? "
        "ORDER BY finished_at DESC", (participant["id"],)).fetchall()
    if not finished:
        await message.answer("Результат пока не зафиксирован. "
                             "Завершите прохождение викторины.")
        return
    quiz_id = finished[0]["quiz_id"]
    await message.answer(result_service.build_personal_result(
        conn, quiz_id, participant["id"]))
