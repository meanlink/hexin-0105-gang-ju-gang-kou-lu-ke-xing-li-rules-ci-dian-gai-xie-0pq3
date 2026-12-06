"""Street-language desk flow and durable binding guarded by live stamps."""
from unittest.mock import patch

from domain import advice, routes, seed
from domain.fields import clock
from runtime import dispatch
from runtime.errors import BusinessError
from tests.desk import DeskTest


class AdviceTests(DeskTest):
    def test_numeric_ambiguity_never_issues_booking_record(self):
        reading = advice.issue(self.conn,seed.passenger("catty"))
        self.assertEqual(reading["state"],"clarification")
        self.assertIn("catty_definition_required",reading["issues"])
        self.assertNotIn("advice",reading)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM baggage_advices").fetchone()[0],0)

    def test_persisted_note_binds_rulebook_line_and_channel(self):
        ruling = self.issue()
        attached = self.bind(ruling)
        self.assertEqual(attached["book"],ruling["book"])
        self.assertEqual(attached["line_revision"],1)
        self.assertEqual(attached["channel"],"cabin")
        self.assertEqual(attached,self.bind(ruling))

    def test_suspended_service_invalidates_stored_advice(self):
        ruling = self.issue()
        routes.suspend(self.conn,{"line":"BAY-SHUTTLE","expected_revision":1,"reason":"Operator closed sailing class"})
        with self.assertRaises(BusinessError) as failure:
            self.bind(ruling)
        self.assertEqual(failure.exception.code,"line_suspended")
        advice.refresh_queue(self.conn)
        self.assertEqual(advice.rechecks(self.conn,{})["rechecks"][0]["reason"],"line_suspended")

    def test_booking_desk_cannot_bind_other_counter_approval(self):
        ruling = self.issue()
        with self.assertRaisesRegex(BusinessError,"authorized counter"):
            self.bind(ruling,counter="EAST-ANNEX")

    def test_advice_expires_at_the_exact_deadline(self):
        ruling = self.issue()
        expiry = clock(ruling,"expires_at")
        with patch("domain.advice.now",return_value=expiry):
            with self.assertRaisesRegex(BusinessError,"ruling expired"):
                self.bind(ruling)

    def test_new_effective_book_before_attach_invalidates_old_copy(self):
        self.draft()
        before = clock({"at":"2040-01-01T08:00:00Z"},"at")
        seed.sign(self.conn,"BOOK-TWO","BAGGAGE-ONE","2040-01-01T08:00:30Z")
        with patch("domain.advice.now",return_value=before):
            ruling = self.issue()
        with patch("domain.advice.now",return_value=before+45):
            with self.assertRaisesRegex(BusinessError,"policy was superseded"):
                self.bind(ruling)

    def test_one_advice_cannot_attach_to_two_reservations(self):
        ruling = self.issue()
        self.bind(ruling)
        with self.assertRaisesRegex(BusinessError,"already linked"):
            self.bind(ruling,booking="BOOK-PASSENGER-18")

    def test_public_viewer_can_get_ruling_but_not_bind_backend_booking(self):
        ruling = dispatch.invoke("issue-baggage-ruling",seed.passenger(),"viewer",self.database)
        payload = {"advice":ruling["advice"],"counter":"EAST-PIER","booking":"BOOK-TEST",
                   "operator_note":"Uploaded counter documentation"}
        with self.assertRaises(BusinessError) as failure:
            dispatch.invoke("attach-baggage-ruling",payload,"viewer",self.database)
        self.assertEqual(failure.exception.status,403)
