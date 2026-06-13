"""Создаёт демонстрационную викторину для проверки бота.

Запуск из корня проекта: python scripts/seed_demo.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import db  # noqa: E402


def main() -> None:
    conn = db.get_connection()
    db.init_db(conn)

    quiz_id = db.create_quiz(
        conn, "Викторина к корпоративу",
        "Демонстрационная викторина: 4 вопроса о компании и общих знаниях.")

    q1 = db.add_question(conn, quiz_id, "В каком году основана компания Telegram?",
                         "single_choice", score=1)
    db.add_option(conn, q1, "2011")
    db.add_option(conn, q1, "2013", is_correct=True)
    db.add_option(conn, q1, "2015")

    q2 = db.add_question(conn, quiz_id, "Какой язык программирования назван "
                         "в честь комедийного шоу?", "single_choice", score=2)
    db.add_option(conn, q2, "Java")
    db.add_option(conn, q2, "Python", is_correct=True)
    db.add_option(conn, q2, "Ruby")

    q3 = db.add_question(conn, quiz_id, "Истина или ложь: SQLite требует "
                         "отдельного сервера базы данных?", "single_choice", score=1)
    db.add_option(conn, q3, "Истина")
    db.add_option(conn, q3, "Ложь", is_correct=True)

    q4 = db.add_question(conn, quiz_id, "Напишите название столицы России.",
                         "short_text", score=2)
    db.add_option(conn, q4, "Москва", is_correct=True)

    db.set_quiz_status(conn, quiz_id, "active")
    print(f"Демо-викторина создана и запущена (id={quiz_id}).")


if __name__ == "__main__":
    main()
