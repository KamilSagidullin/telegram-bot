"""Модуль данных: инициализация БД SQLite и функции доступа к таблицам.

Схема соответствует таблице 10 курсовой работы (quiz, question, answer_option,
participant, participant_answer, result).
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS quiz (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'active', 'finished')),
    start_time  TEXT,
    finish_time TEXT
);

CREATE TABLE IF NOT EXISTS question (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_id   INTEGER NOT NULL REFERENCES quiz(id) ON DELETE CASCADE,
    text      TEXT NOT NULL,
    type      TEXT NOT NULL DEFAULT 'single_choice'
              CHECK (type IN ('single_choice', 'short_text')),
    score     INTEGER NOT NULL DEFAULT 1,
    order_num INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS answer_option (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES question(id) ON DELETE CASCADE,
    text        TEXT NOT NULL,
    is_correct  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS participant (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    role        TEXT NOT NULL DEFAULT 'participant'
                CHECK (role IN ('participant', 'organizer', 'admin')),
    joined_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS participant_answer (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    participant_id     INTEGER NOT NULL REFERENCES participant(id),
    question_id        INTEGER NOT NULL REFERENCES question(id),
    answer_text        TEXT,
    selected_option_id INTEGER REFERENCES answer_option(id),
    is_correct         INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT NOT NULL,
    UNIQUE (participant_id, question_id)
);

CREATE TABLE IF NOT EXISTS result (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_id        INTEGER NOT NULL REFERENCES quiz(id),
    participant_id INTEGER NOT NULL REFERENCES participant(id),
    total_score    INTEGER NOT NULL DEFAULT 0,
    place          INTEGER,
    finished_at    TEXT NOT NULL,
    UNIQUE (quiz_id, participant_id)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Открывает соединение с БД и включает контроль внешних ключей."""
    conn = sqlite3.connect(db_path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Создаёт таблицы, если они ещё не созданы."""
    conn.executescript(SCHEMA)
    conn.commit()


# ---------- participant ----------

def get_or_create_participant(conn, telegram_id: int, name: str) -> sqlite3.Row:
    """Регистрирует пользователя при первом обращении (ФТ-1)."""
    row = conn.execute(
        "SELECT * FROM participant WHERE telegram_id = ?", (telegram_id,)
    ).fetchone()
    if row:
        return row
    conn.execute(
        "INSERT INTO participant (telegram_id, name, role, joined_at) "
        "VALUES (?, ?, 'participant', ?)",
        (telegram_id, name, _now()),
    )
    conn.commit()
    return conn.execute(
        "SELECT * FROM participant WHERE telegram_id = ?", (telegram_id,)
    ).fetchone()


def get_participant(conn, telegram_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM participant WHERE telegram_id = ?", (telegram_id,)
    ).fetchone()


def set_role(conn, telegram_id: int, role: str) -> bool:
    """Назначает роль пользователю (ФТ-8, команда /grant_role)."""
    cur = conn.execute(
        "UPDATE participant SET role = ? WHERE telegram_id = ?", (role, telegram_id)
    )
    conn.commit()
    return cur.rowcount > 0


# ---------- quiz ----------

def create_quiz(conn, title: str, description: str = "") -> int:
    cur = conn.execute(
        "INSERT INTO quiz (title, description, status) VALUES (?, ?, 'draft')",
        (title, description),
    )
    conn.commit()
    return cur.lastrowid


def get_quiz(conn, quiz_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM quiz WHERE id = ?", (quiz_id,)).fetchone()


def get_active_quizzes(conn) -> list[sqlite3.Row]:
    """Список активных викторин (ФТ-2)."""
    return conn.execute(
        "SELECT * FROM quiz WHERE status = 'active' ORDER BY id"
    ).fetchall()


def set_quiz_status(conn, quiz_id: int, status: str) -> None:
    field = {"active": "start_time", "finished": "finish_time"}.get(status)
    if field:
        conn.execute(
            f"UPDATE quiz SET status = ?, {field} = ? WHERE id = ?",
            (status, _now(), quiz_id),
        )
    else:
        conn.execute("UPDATE quiz SET status = ? WHERE id = ?", (status, quiz_id))
    conn.commit()


# ---------- question / answer_option ----------

def add_question(conn, quiz_id: int, text: str, qtype: str = "single_choice",
                 score: int = 1, order_num: int | None = None) -> int:
    if order_num is None:
        row = conn.execute(
            "SELECT COALESCE(MAX(order_num), 0) + 1 AS n FROM question WHERE quiz_id = ?",
            (quiz_id,),
        ).fetchone()
        order_num = row["n"]
    cur = conn.execute(
        "INSERT INTO question (quiz_id, text, type, score, order_num) "
        "VALUES (?, ?, ?, ?, ?)",
        (quiz_id, text, qtype, score, order_num),
    )
    conn.commit()
    return cur.lastrowid


def add_option(conn, question_id: int, text: str, is_correct: bool = False) -> int:
    cur = conn.execute(
        "INSERT INTO answer_option (question_id, text, is_correct) VALUES (?, ?, ?)",
        (question_id, text, int(is_correct)),
    )
    conn.commit()
    return cur.lastrowid


def get_questions(conn, quiz_id: int) -> list[sqlite3.Row]:
    """Вопросы викторины в заданном порядке (ФТ-3)."""
    return conn.execute(
        "SELECT * FROM question WHERE quiz_id = ? ORDER BY order_num", (quiz_id,)
    ).fetchall()


def get_question(conn, question_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM question WHERE id = ?", (question_id,)
    ).fetchone()


def get_options(conn, question_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM answer_option WHERE question_id = ? ORDER BY id",
        (question_id,),
    ).fetchall()


# ---------- participant_answer ----------

def record_answer(conn, participant_id: int, question_id: int, *,
                  answer_text: str | None = None,
                  selected_option_id: int | None = None,
                  is_correct: bool) -> bool:
    """Сохраняет ответ участника (ФТ-6). Повторный ответ отклоняется.

    Возвращает True, если ответ записан, и False, если ответ уже был принят.
    """
    try:
        conn.execute(
            "INSERT INTO participant_answer "
            "(participant_id, question_id, answer_text, selected_option_id, "
            " is_correct, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (participant_id, question_id, answer_text, selected_option_id,
             int(is_correct), _now()),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def get_answers_for_quiz(conn, participant_id: int, quiz_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT pa.* FROM participant_answer pa "
        "JOIN question q ON q.id = pa.question_id "
        "WHERE pa.participant_id = ? AND q.quiz_id = ? ORDER BY q.order_num",
        (participant_id, quiz_id),
    ).fetchall()


# ---------- result ----------

def save_result(conn, quiz_id: int, participant_id: int, total_score: int) -> None:
    conn.execute(
        "INSERT INTO result (quiz_id, participant_id, total_score, finished_at) "
        "VALUES (?, ?, ?, ?) "
        "ON CONFLICT (quiz_id, participant_id) DO UPDATE SET "
        "total_score = excluded.total_score, finished_at = excluded.finished_at",
        (quiz_id, participant_id, total_score, _now()),
    )
    conn.commit()


def get_results(conn, quiz_id: int) -> list[sqlite3.Row]:
    """Результаты викторины по убыванию баллов (ФТ-7)."""
    return conn.execute(
        "SELECT r.*, p.name FROM result r "
        "JOIN participant p ON p.id = r.participant_id "
        "WHERE r.quiz_id = ? ORDER BY r.total_score DESC, r.finished_at",
        (quiz_id,),
    ).fetchall()


def update_places(conn, quiz_id: int) -> None:
    """Пересчитывает места участников в рейтинге."""
    rows = get_results(conn, quiz_id)
    for place, row in enumerate(rows, start=1):
        conn.execute("UPDATE result SET place = ? WHERE id = ?", (place, row["id"]))
    conn.commit()


def get_personal_result(conn, quiz_id: int, participant_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM result WHERE quiz_id = ? AND participant_id = ?",
        (quiz_id, participant_id),
    ).fetchone()
