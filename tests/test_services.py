"""Автотесты бизнес-логики и модуля данных.

Каждый тест помечен кодом проверяемого требования (ФТ-1 … ФТ-8, НФТ)
для трассировки «требование — тест» (см. главу «Тестирование» курсовой работы).
Запуск: python -m unittest discover tests -v
"""
import unittest

from database import db
from services import answer_checker, quiz_service, result_service


def make_quiz(conn):
    """Создаёт тестовую викторину: 2 закрытых вопроса + 1 текстовый."""
    quiz_id = db.create_quiz(conn, "Тестовая викторина")
    q1 = db.add_question(conn, quiz_id, "2 + 2 = ?", "single_choice", score=1)
    db.add_option(conn, q1, "3", False)
    ok1 = db.add_option(conn, q1, "4", True)
    q2 = db.add_question(conn, quiz_id, "Столица Франции?", "single_choice", score=2)
    ok2 = db.add_option(conn, q2, "Париж", True)
    db.add_option(conn, q2, "Лион", False)
    q3 = db.add_question(conn, quiz_id, "Какая планета третья от Солнца?",
                         "short_text", score=3)
    db.add_option(conn, q3, "Земля", True)
    db.set_quiz_status(conn, quiz_id, "active")
    return quiz_id, (q1, ok1), (q2, ok2), q3


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.conn = db.get_connection(":memory:")
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()


class TestRegistration(BaseCase):
    def test_ft1_registration_on_first_start(self):
        """ФТ-1: пользователь регистрируется при первом обращении."""
        p = db.get_or_create_participant(self.conn, 100, "Анна")
        self.assertEqual(p["role"], "participant")
        again = db.get_or_create_participant(self.conn, 100, "Анна")
        self.assertEqual(p["id"], again["id"])  # повторный /start не дублирует

    def test_ft2_active_quiz_list(self):
        """ФТ-2: участнику доступен список только активных викторин."""
        make_quiz(self.conn)
        db.create_quiz(self.conn, "Черновик")  # остаётся draft
        active = db.get_active_quizzes(self.conn)
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["title"], "Тестовая викторина")


class TestQuestionFlow(BaseCase):
    def test_ft3_questions_in_order(self):
        """ФТ-3: вопросы выдаются последовательно, в заданном порядке."""
        quiz_id, (q1, ok1), (q2, _), q3 = make_quiz(self.conn)
        p = db.get_or_create_participant(self.conn, 1, "Игорь")
        first = quiz_service.get_next_question(self.conn, p["id"], quiz_id)
        self.assertEqual(first["id"], q1)
        quiz_service.submit_answer(self.conn, p["id"], q1, selected_option_id=ok1)
        second = quiz_service.get_next_question(self.conn, p["id"], quiz_id)
        self.assertEqual(second["id"], q2)

    def test_ft5_correct_answer_scores(self):
        """ФТ-5: правильный ответ распознаётся и начисляются баллы."""
        quiz_id, (q1, ok1), _, _ = make_quiz(self.conn)
        p = db.get_or_create_participant(self.conn, 2, "Олег")
        out = quiz_service.submit_answer(self.conn, p["id"], q1,
                                         selected_option_id=ok1)
        self.assertTrue(out.accepted and out.is_correct)
        self.assertEqual(out.earned, 1)

    def test_ft5_wrong_answer_no_score(self):
        """ФТ-5: неправильный ответ сохраняется без начисления баллов."""
        quiz_id, (q1, ok1), _, _ = make_quiz(self.conn)
        wrong = [o for o in db.get_options(self.conn, q1) if not o["is_correct"]][0]
        p = db.get_or_create_participant(self.conn, 3, "Мария")
        out = quiz_service.submit_answer(self.conn, p["id"], q1,
                                         selected_option_id=wrong["id"])
        self.assertTrue(out.accepted)
        self.assertFalse(out.is_correct)
        self.assertEqual(out.earned, 0)

    def test_ft4_short_text_normalization(self):
        """ФТ-4/ФТ-5: текстовый ответ принимается и нормализуется."""
        self.assertTrue(answer_checker.normalize_text("  ЗемлЯ. ") == "земля")
        quiz_id, _, _, q3 = make_quiz(self.conn)
        self.assertTrue(answer_checker.check_short_text(self.conn, q3, " зЕмля!"))
        self.assertFalse(answer_checker.check_short_text(self.conn, q3, "Марс"))

    def test_nft_duplicate_answer_rejected(self):
        """НФТ «Надёжность»: повторный ответ на вопрос отклоняется."""
        quiz_id, (q1, ok1), _, _ = make_quiz(self.conn)
        p = db.get_or_create_participant(self.conn, 4, "Пётр")
        first = quiz_service.submit_answer(self.conn, p["id"], q1,
                                           selected_option_id=ok1)
        second = quiz_service.submit_answer(self.conn, p["id"], q1,
                                            selected_option_id=ok1)
        self.assertTrue(first.accepted)
        self.assertFalse(second.accepted)
        self.assertIn("уже принят", second.message)

    def test_nft_invalid_format_message(self):
        """НФТ «Надёжность»: некорректный формат — сообщение об ошибке, ответ не теряется."""
        quiz_id, _, _, q3 = make_quiz(self.conn)
        p = db.get_or_create_participant(self.conn, 5, "Зоя")
        out = quiz_service.submit_answer(self.conn, p["id"], q3, answer_text="   ")
        self.assertFalse(out.accepted)
        self.assertIn("распознать", out.message)
        # после ошибки корректный ответ принимается
        out2 = quiz_service.submit_answer(self.conn, p["id"], q3, answer_text="Земля")
        self.assertTrue(out2.accepted and out2.is_correct)


class TestResults(BaseCase):
    def _pass_quiz(self, telegram_id, name, answers_correct):
        quiz_id, (q1, ok1), (q2, ok2), q3 = self.fixture
        p = db.get_or_create_participant(self.conn, telegram_id, name)
        wrong1 = [o for o in db.get_options(self.conn, q1) if not o["is_correct"]][0]
        wrong2 = [o for o in db.get_options(self.conn, q2) if not o["is_correct"]][0]
        quiz_service.submit_answer(
            self.conn, p["id"], q1,
            selected_option_id=ok1 if answers_correct[0] else wrong1["id"])
        quiz_service.submit_answer(
            self.conn, p["id"], q2,
            selected_option_id=ok2 if answers_correct[1] else wrong2["id"])
        quiz_service.submit_answer(
            self.conn, p["id"], q3,
            answer_text="Земля" if answers_correct[2] else "Марс")
        return p

    def setUp(self):
        super().setUp()
        self.fixture = make_quiz(self.conn)

    def test_ft6_result_saved(self):
        """ФТ-6: итоговый результат сохраняется после последнего ответа."""
        quiz_id = self.fixture[0]
        p = self._pass_quiz(10, "Анна", (True, True, True))
        res = db.get_personal_result(self.conn, quiz_id, p["id"])
        self.assertIsNotNone(res)
        self.assertEqual(res["total_score"], 6)  # 1 + 2 + 3

    def test_ft7_rating_order_and_places(self):
        """ФТ-7: рейтинг формируется по убыванию баллов, места корректны."""
        quiz_id = self.fixture[0]
        self._pass_quiz(11, "Анна", (True, True, True))    # 6 баллов
        self._pass_quiz(12, "Борис", (True, False, False)) # 1 балл
        self._pass_quiz(13, "Вера", (True, True, False))   # 3 балла
        rows = db.get_results(self.conn, quiz_id)
        self.assertEqual([r["name"] for r in rows], ["Анна", "Вера", "Борис"])
        self.assertEqual([r["place"] for r in rows], [1, 2, 3])
        report = result_service.build_report(self.conn, quiz_id)
        self.assertIn("Анна", report)

    def test_ft6_personal_result_text(self):
        """ФТ-6: участник получает личный итог с местом в рейтинге."""
        quiz_id = self.fixture[0]
        p = self._pass_quiz(14, "Анна", (True, True, True))
        text = result_service.build_personal_result(self.conn, quiz_id, p["id"])
        self.assertIn("6 балл", text)
        self.assertIn("Место в рейтинге: 1", text)


class TestAccess(BaseCase):
    def test_ft8_role_check(self):
        """ФТ-8: служебные функции доступны только организатору/администратору."""
        db.get_or_create_participant(self.conn, 20, "Гость")
        self.assertFalse(result_service.has_role(self.conn, 20, "organizer", "admin"))
        db.set_role(self.conn, 20, "organizer")
        self.assertTrue(result_service.has_role(self.conn, 20, "organizer", "admin"))

    def test_ft8_grant_role_unknown_user(self):
        """ФТ-8: нельзя назначить роль незарегистрированному пользователю."""
        self.assertFalse(db.set_role(self.conn, 999, "organizer"))


class TestQuizLifecycle(BaseCase):
    def test_ft12_status_transitions(self):
        """ФТ-12 (табл. 6, п. 12): запуск и завершение меняют статус викторины."""
        quiz_id = db.create_quiz(self.conn, "Викторина")
        self.assertEqual(db.get_quiz(self.conn, quiz_id)["status"], "draft")
        db.set_quiz_status(self.conn, quiz_id, "active")
        q = db.get_quiz(self.conn, quiz_id)
        self.assertEqual(q["status"], "active")
        self.assertIsNotNone(q["start_time"])
        db.set_quiz_status(self.conn, quiz_id, "finished")
        q = db.get_quiz(self.conn, quiz_id)
        self.assertEqual(q["status"], "finished")
        self.assertIsNotNone(q["finish_time"])


if __name__ == "__main__":
    unittest.main()
