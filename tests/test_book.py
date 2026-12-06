"""Scheduled bilingual rulebook publication and drift-safe glossary editing."""
from datetime import datetime, timezone

from domain import advice, book, seed, wording
from runtime.errors import BusinessError
from tests.desk import DeskTest


class BookTests(DeskTest):
    def test_future_travel_cannot_unlock_future_release(self):
        self.draft()
        seed.sign(self.conn,"BOOK-TWO","BAGGAGE-ONE","2040-01-01T00:00:00Z")
        before = int(datetime(2039,12,31,tzinfo=timezone.utc).timestamp())
        result = advice.analysis(self.conn,seed.passenger(expected_book="BOOK-TWO"),before)
        self.assertEqual(result["state"],"refresh_book")
        self.assertEqual(result["book"],"BAGGAGE-ONE")
        self.assertEqual(book.active(self.conn,before+86400)["book"],"BOOK-TWO")

    def test_review_proof_invalidated_by_new_glossary_revision(self):
        self.draft()
        reviewed = book.review(self.conn,{"book":"BOOK-TWO"})
        wording.put_term(self.conn,seed.term_for("portmanteau",book="BOOK-TWO"))
        payload = {"book":"BOOK-TWO","base":"BAGGAGE-ONE","effective_at":"2040-01-01T00:00:00Z",
                   "expected_digest":reviewed["digest"],"expected_edit":1,"release_ref":"REVIEW-RULES-DAY"}
        with self.assertRaisesRegex(BusinessError,"no longer match"):
            book.publish(self.conn,payload)

    def test_signed_book_cannot_change_after_release(self):
        self.draft()
        seed.sign(self.conn,"BOOK-TWO","BAGGAGE-ONE","2040-01-01T00:00:00Z")
        with self.assertRaisesRegex(BusinessError,"Book was signed"):
            wording.put_term(self.conn,seed.term_for("portmanteau",book="BOOK-TWO"))

    def test_last_alias_in_one_locale_blocks_release(self):
        self.draft()
        wording.remove_term(self.conn,seed.term_for("运动装备",book="BOOK-TWO",locale="zh"))
        review = book.review(self.conn,{"book":"BOOK-TWO"})
        self.assertIn("terms_missing:zh:sports-gear",review["issues"])
        with self.assertRaisesRegex(BusinessError,"terms_missing"):
            seed.sign(self.conn,"BOOK-TWO","BAGGAGE-ONE","2040-01-01T00:00:00Z")

    def test_reserved_unit_cannot_consume_luggage_weight_slot(self):
        self.draft()
        with self.assertRaisesRegex(BusinessError,"reserved"):
            wording.put_term(self.conn,seed.term_for("kg",book="BOOK-TWO"))

    def test_desk_override_stays_local_and_in_same_grammatical_slot(self):
        common = wording.terms(self.conn,"BAGGAGE-ONE","en","EAST-PIER")[("duffel",)]
        local = wording.terms(self.conn,"BAGGAGE-ONE","en","EAST-ANNEX")[("duffel",)]
        self.assertEqual(common["target"],"case")
        self.assertEqual(local["target"],"camp-kit")
        self.assertEqual(common["slot"],local["slot"])

    def test_two_successor_drafts_cannot_both_sign_on_old_base(self):
        self.draft()
        self.draft("BOOK-OTHER")
        seed.sign(self.conn,"BOOK-TWO","BAGGAGE-ONE","2040-01-01T00:00:00Z")
        with self.assertRaisesRegex(BusinessError,"chain advanced"):
            seed.sign(self.conn,"BOOK-OTHER","BAGGAGE-ONE","2040-05-01T00:00:00Z")
