"""Обработчики команд организатора: /create_quiz, /add_question, /start_quiz,
/finish_quiz, /report. Доступ ограничен ролями organizer и admin (ФТ-8)."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from database import db
from services import result_service

router = Router(name="organizer")


class CreateQuiz(StatesGroup):
    """Состояния диалога создания викторины."""
    title = State()
    question_text = State()
    question_options = State()


def _allowed(conn, message: Message) -> bool:
    return result_service.has_role(conn, message.from_user.id, "organizer", "admin")


async def _deny(message: Message) -> None:
    await message.answer(result_service.access_denied_message())


@router.message(Command("create_quiz"))
async def cmd_create_quiz(message: Message, conn, state: FSMContext) -> None:
    """Начало диалога создания викторины (ФТ-11 из таблицы 6)."""
    if not _allowed(conn, message):
        await _deny(message)
        return
    await state.set_state(CreateQuiz.title)
    await message.answer("Введите название викторины:")


@router.message(CreateQuiz.title)
async def quiz_title(message: Message, conn, state: FSMContext) -> None:
    quiz_id = db.create_quiz(conn, message.text.strip())
    await state.update_data(quiz_id=quiz_id)
    await state.set_state(CreateQuiz.question_text)
    await message.answer(
        f"Викторина создана (id={quiz_id}, статус «черновик»).\n"
        "Отправьте текст первого вопроса или /done для завершения.")


@router.message(CreateQuiz.question_text, Command("done"))
async def quiz_done(message: Message, conn, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    await message.answer(
        f"Викторина id={data['quiz_id']} сохранена. "
        "Запустите её командой /start_quiz, когда будете готовы.")


@router.message(CreateQuiz.question_text)
async def question_text(message: Message, conn, state: FSMContext) -> None:
    data = await state.get_data()
    qid = db.add_question(conn, data["quiz_id"], message.text.strip())
    await state.update_data(question_id=qid)
    await state.set_state(CreateQuiz.question_options)
    await message.answer(
        "Отправьте варианты ответа, каждый с новой строки.\n"
        "Правильный вариант пометьте звёздочкой (*) в начале строки.")


@router.message(CreateQuiz.question_options)
async def question_options(message: Message, conn, state: FSMContext) -> None:
    data = await state.get_data()
    lines = [l.strip() for l in message.text.splitlines() if l.strip()]
    if not any(l.startswith("*") for l in lines):
        await message.answer("Пометьте правильный вариант звёздочкой (*) и отправьте снова.")
        return
    for line in lines:
        is_correct = line.startswith("*")
        db.add_option(conn, data["question_id"], line.lstrip("* ").strip(), is_correct)
    await state.set_state(CreateQuiz.question_text)
    await message.answer("Вопрос сохранён. Отправьте следующий вопрос или /done.")


@router.message(Command("start_quiz"))
async def cmd_start_quiz(message: Message, conn) -> None:
    """Перевод викторины в активное состояние (ФТ-12)."""
    if not _allowed(conn, message):
        await _deny(message)
        return
    parts = message.text.split()
    drafts = conn.execute(
        "SELECT * FROM quiz WHERE status = 'draft' ORDER BY id DESC").fetchall()
    if len(parts) > 1 and parts[1].isdigit():
        quiz_id = int(parts[1])
    elif drafts:
        quiz_id = drafts[0]["id"]
    else:
        await message.answer("Нет викторин в статусе «черновик».")
        return
    db.set_quiz_status(conn, quiz_id, "active")
    await message.answer(f"Викторина id={quiz_id} запущена. Участники могут подключаться.")


@router.message(Command("finish_quiz"))
async def cmd_finish_quiz(message: Message, conn) -> None:
    """Завершение викторины и фиксация итогов (ФТ-12, ФТ-13)."""
    if not _allowed(conn, message):
        await _deny(message)
        return
    parts = message.text.split()
    active = db.get_active_quizzes(conn)
    if len(parts) > 1 and parts[1].isdigit():
        quiz_id = int(parts[1])
    elif active:
        quiz_id = active[0]["id"]
    else:
        await message.answer("Нет активных викторин.")
        return
    db.set_quiz_status(conn, quiz_id, "finished")
    db.update_places(conn, quiz_id)
    await message.answer(
        f"Викторина id={quiz_id} завершена.\n\n"
        + result_service.build_report(conn, quiz_id))


@router.message(Command("report"))
async def cmd_report(message: Message, conn) -> None:
    """Просмотр рейтинга и статистики (ФТ-7)."""
    if not _allowed(conn, message):
        await _deny(message)
        return
    parts = message.text.split()
    if len(parts) > 1 and parts[1].isdigit():
        quiz_id = int(parts[1])
    else:
        last = conn.execute(
            "SELECT id FROM quiz ORDER BY id DESC LIMIT 1").fetchone()
        if last is None:
            await message.answer("Викторины ещё не созданы.")
            return
        quiz_id = last["id"]
    await message.answer(result_service.build_report(conn, quiz_id))
