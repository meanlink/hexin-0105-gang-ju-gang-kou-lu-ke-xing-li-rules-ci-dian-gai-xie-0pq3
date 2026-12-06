"""Jurisdiction, timetable versions and operator suspension."""
from domain import routes, seed
from runtime.errors import BusinessError
from tests.desk import DeskTest


class RouteTests(DeskTest):
    def test_two_carriers_shared_terminal_require_sailing_selection(self):
        result = self.read(sailing=None,day="2041-08-11")
        self.assertEqual(result["state"],"select_sailing")
        self.assertEqual([it["sailing"] for it in result["choices"]],["BOAT-SHUTTLE","BOAT-DECK"])

    def test_named_line_can_fill_missing_destination_in_same_jurisdiction(self):
        result = self.read(query="carry-on case 7 kg 50 x 30 x 22 cm",
                           sailing=None,line="BAY-SHUTTLE",day="2041-08-11")
        self.assertEqual(result["sailing"]["sailing"],"BOAT-SHUTTLE")
        self.assertEqual(result["selected"]["outcome"],"cabin")

    def test_counter_cannot_quote_foreign_sailing(self):
        result = self.read(query="camp kit 7 kg 50 x 30 x 22 cm",sailing="BOAT-NORTH")
        self.assertEqual(result["state"],"route_rejected")
        self.assertEqual(result["reason"],"foreign_counter")
        self.assertNotIn("selected",result)

    def test_selected_sailing_stays_bound_to_requested_direction(self):
        result = self.read(query="camp kit from Pier 2 to Island Landing 7 kg 50 x 30 x 22 cm")
        self.assertEqual(result["reason"],"conflicting_sailing")
        self.assertNotIn("sailing",result)

    def test_revised_vessel_invalidates_linked_timetable_revision(self):
        routes.revise_line(self.conn,seed.line_for("BAY-SHUTTLE",expected_revision=1,vessel_class="roamer"))
        with self.assertRaises(BusinessError) as failure:
            routes.sailing(self.conn,"BOAT-SHUTTLE")
        self.assertEqual(failure.exception.code,"sailing_superseded")

    def test_suspended_named_line_cannot_fallback_to_competing_operator(self):
        routes.suspend(self.conn,{"line":"BAY-SHUTTLE","expected_revision":1,"reason":"Dock ramp no longer in service"})
        result = self.read(sailing=None,line="BAY-SHUTTLE",day="2041-08-11")
        self.assertEqual(result["reason"],"line_suspended")
        self.assertFalse(result.get("choices"))
        generic = self.read(sailing=None,day="2041-08-11")
        self.assertEqual(generic["sailing"]["sailing"],"BOAT-DECK")

    def test_terminal_number_in_alias_is_not_unqualified_measurement(self):
        result = self.read("dock_number",sailing="BOAT-ANNEX")
        self.assertEqual(result["state"],"permitted")
        self.assertEqual(result["intent"]["pieces"],1)
        self.assertEqual(result["intent"]["weight_g"],9000)
