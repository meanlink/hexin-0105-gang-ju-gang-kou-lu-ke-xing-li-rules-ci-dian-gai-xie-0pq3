"""Local carrier and manifested deck constraints govern booking guidance."""
from domain import policies, seed
from runtime.errors import BusinessError
from tests.desk import DeskTest


class PolicyTests(DeskTest):
    def test_route_specific_cabin_entitlement_beats_generic_hold(self):
        result = self.read()
        self.assertEqual(result["selected"]["rule"],"BAY-CABIN-CASE")
        self.assertEqual(result["selected"]["scope"]["vessel_class"],"shuttle")
        self.assertEqual([rule["outcome"] for rule in result["alternatives"]],["hold"])

    def test_same_luggage_on_other_carrier_has_different_allowance(self):
        result = self.read(sailing="BOAT-DECK")
        self.assertEqual(result["sailing"]["operator"],"NORTH-LINK")
        self.assertEqual(result["selected"]["outcome"],"hold")
        self.assertFalse(result["alternatives"])

    def test_operator_veto_precedes_generic_deck_grant(self):
        result = self.read("bike_open")
        self.assertTrue(result["sailing"]["cargo_deck"])
        self.assertEqual(result["state"],"not_admissible")
        self.assertEqual(result["selected"]["rule"],"BAY-OPEN-VETO")

    def test_foldable_item_name_is_not_evidence_of_current_fold_state(self):
        result = self.read(query="folding bike 12 kg 83 x 61 x 31 cm")
        self.assertEqual(result["state"],"clarification")
        self.assertEqual(result["issues"],["fold_state_required"])

    def test_deck_rule_needs_actual_vessel_manifest_capability(self):
        result = self.read(counter="NORTH-PIER",sailing="BOAT-NORTH",
                           query="camp kit to Island Landing 8 kg 50 x 30 x 22 cm")
        self.assertEqual(result["state"],"not_admissible")
        self.assertEqual(result["excluded_rules"],[{"rule":"PORT-KIT-DECK","violations":["no_cargo_deck"]}])

    def test_rule_carrier_must_own_line(self):
        self.draft()
        body = seed.rules_for("BAY-CABIN-CASE",book="BOOK-TWO",carrier="NORTH-LINK")
        with self.assertRaisesRegex(BusinessError,"does not operate"):
            policies.put_rule(self.conn,body)

    def test_genuine_weight_profiles_can_change_selected_channel(self):
        metric = self.read("catty",measure_profile="metric-catty")
        regional = self.read("catty",measure_profile="regional-catty")
        self.assertEqual(metric["intent"]["weight_g"],7000)
        self.assertEqual(regional["intent"]["weight_g"],8400)
        self.assertEqual((metric["selected"]["outcome"],regional["selected"]["outcome"]),("cabin","hold"))
