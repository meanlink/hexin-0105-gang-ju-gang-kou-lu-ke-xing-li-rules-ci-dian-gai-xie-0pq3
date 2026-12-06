"""Generic "big item" disambiguation through one yes/no question at a time."""
from unittest.mock import patch

from domain import advice, inquiry, seed
from domain.fields import clock
from runtime.errors import BusinessError
from tests.desk import DeskTest


class BulkyInquiryTests(DeskTest):
    def bulky_base(self):
        return {"locale": "zh", "counter": "EAST-PIER", "sailing": "BOAT-SHUTTLE",
                "query": "大件 从东码头 到海岛客站 12公斤 83×61×31厘米 已折叠"}

    def bulky(self, **changes):
        body = self.bulky_base()
        body.update(changes)
        return advice.inspect(self.conn, body)

    def answer(self, body, question, reply):
        body.update({"bulky_answer": reply, "bulky_digest": question["book_digest"],
                     "bulky_question_id": question["question_id"],
                     "bulky_candidates": question["candidates"]})
        return body

    def test_first_question_targets_the_most_observed_counter_category(self):
        question = self.bulky()
        self.assertEqual(question["state"], "bulky_question")
        self.assertEqual(question["question_id"], "case")
        self.assertEqual(question["candidates"], ["case", "bike", "camp-kit", "sports-gear"])
        # A single yes settles the majority (7 of 10) reading in one answer.
        body = self.answer({}, question, "是")
        ruling = advice.issue(self.conn, {**self.bulky_base(), **body})
        self.assertEqual(ruling["state"], "permitted")
        self.assertEqual(ruling["intent"]["item"], "case")

    def test_each_no_removes_only_one_meaning_and_asks_the_next_question(self):
        first = self.bulky()
        body = self.answer({}, first, "否")
        second = self.bulky(**body)
        self.assertEqual(second["question_id"], "bike")
        self.assertEqual(second["candidates"], ["bike", "camp-kit", "sports-gear"])
        body = self.answer(body, second, "是")
        ruling = advice.issue(self.conn, {**self.bulky_base(), **body})
        self.assertEqual(ruling["intent"]["item"], "bike")
        self.assertEqual(ruling["selected"]["rule"], "BAY-FOLDED-HOLD")
        self.assertIn("advice", ruling)

    def test_worst_case_traveller_needs_at_most_three_questions(self):
        question = self.bulky()
        body, asked = {}, []
        for _ in range(3):
            asked.append(question["question_id"])
            body = self.answer(body, question, "否")
            question = self.bulky(**body)
        self.assertEqual(asked, ["case", "bike", "camp-kit"])
        self.assertEqual(question["question_id"], "sports-gear")
        body = self.answer(body, question, "是")
        ruling = advice.issue(self.conn, {**self.bulky_base(), **body})
        self.assertEqual(ruling["intent"]["item"], "sports-gear")

    def test_ruling_out_every_category_is_rejected_not_silently_resolved(self):
        question = self.bulky()
        body = {}
        for _ in range(4):
            body = self.answer(body, question, "否")
            try:
                question = self.bulky(**body)
            except BusinessError as error:
                self.assertEqual(error.code, "bulky_candidates_exhausted")
                return
        self.fail("exhausting every candidate must raise bulky_candidates_exhausted")

    def test_non_boolean_answer_is_rejected(self):
        question = self.bulky()
        body = self.answer({}, question, "可能")
        with self.assertRaisesRegex(BusinessError, "yes/no"):
            self.bulky(**body)

    def test_counter_history_alone_drives_question_order(self):
        # A counter without history falls back to the stable item ordering.
        north = advice.inspect(self.conn, {**self.bulky_base(), "counter": "NORTH-PIER"})
        self.assertEqual(north["question_id"], "bike")
        inquiry.record_observation(self.conn,
                                   {"counter": "NORTH-PIER", "item": "sports-gear", "observed": 9})
        north = advice.inspect(self.conn, {**self.bulky_base(), "counter": "NORTH-PIER"})
        self.assertEqual(north["question_id"], "sports-gear")

    def test_english_generic_phrase_opens_the_same_inquiry(self):
        question = advice.inspect(self.conn, {
            "locale": "en", "counter": "EAST-PIER", "sailing": "BOAT-SHUTTLE",
            "query": "big item 12 kg 83 x 61 x 31 cm"})
        self.assertEqual(question["state"], "bulky_question")
        self.assertIn("suitcase", question["ask"]["en"])

    def test_generic_phrase_and_concrete_item_alias_conflict(self):
        result = advice.inspect(self.conn, {**self.bulky_base(),
                                            "query": "大件 行李箱 12公斤 83×61×31厘米"})
        self.assertEqual(result["state"], "clarification")
        self.assertIn("bulky_item_conflict", result["issues"])

    def test_late_answer_against_superseded_book_cannot_remove_new_meaning(self):
        first = self.bulky()
        body = self.answer({}, first, "否")
        second = self.bulky(**body)
        body = self.answer(body, second, "是")
        self.draft()
        effective = clock({"at": "2040-01-01T00:00:00Z"}, "at")
        seed.sign(self.conn, "BOOK-TWO", "BAGGAGE-ONE", "2040-01-01T00:00:00Z")
        with patch("domain.advice.now", return_value=effective + 10):
            with self.assertRaisesRegex(BusinessError, "superseded rulebook") as failure:
                advice.inspect(self.conn, {**self.bulky_base(), **body})
            self.assertEqual(failure.exception.code, "bulky_question_superseded")
            # Re-asking issues a question bound to the new digest; the old answer had no effect.
            fresh = advice.inspect(self.conn, self.bulky_base())
            self.assertNotEqual(fresh["book_digest"], first["book_digest"])
            self.assertEqual(fresh["candidates"], ["case", "bike", "camp-kit", "sports-gear"])

    def test_question_id_must_match_the_issued_question(self):
        question = self.bulky()
        body = {"bulky_answer": "是", "bulky_digest": question["book_digest"],
                "bulky_question_id": "bike", "bulky_candidates": question["candidates"]}
        with self.assertRaisesRegex(BusinessError, "head of the issued"):
            self.bulky(**body)
