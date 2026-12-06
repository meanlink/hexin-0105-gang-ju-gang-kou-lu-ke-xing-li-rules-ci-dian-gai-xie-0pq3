"""Measure parser's exact integer limits and uncertainty preservation."""
import unittest

from domain import dimensions
from domain.fields import words


class DimensionTests(unittest.TestCase):
    def parse(self,query,profile=None):
        return dimensions.collect(query,words(query),set(),profile)

    def test_ceiling_conversion_does_not_round_away_weight(self):
        result = self.parse("1 lb 9 in x 12 in x 6 in")
        self.assertFalse(result["issues"])
        self.assertEqual(result["weight_g"],454)
        self.assertEqual(result["dimension_mm"],[305,229,153])

    def test_multiple_axes_can_use_final_explicit_unit(self):
        result = self.parse("7.5 kg 22×55×35厘米")
        self.assertEqual(result["weight_g"],7500)
        self.assertEqual(result["dimension_mm"],[550,350,220])

    def test_catty_profile_cannot_be_inferred_from_locale(self):
        result = self.parse("14斤 55×35×22厘米")
        self.assertIsNone(result["weight_g"])
        self.assertEqual(result["issues"],["catty_definition_required"])
        self.assertEqual(self.parse("14斤","metric-catty")["weight_g"],7000)
        self.assertEqual(self.parse("14斤","regional-catty")["weight_g"],8400)

    def test_two_axes_need_missing_third_dimension(self):
        parsed = self.parse("8 kg 50×35 cm")
        self.assertIn("dimension_axis_count",parsed["issues"])
        self.assertIsNone(parsed["dimension_mm"])

    def test_dangling_separator_never_completes_size(self):
        parsed = self.parse("8 kg 50 cm × 40 cm × 30 cm ×")
        self.assertEqual(parsed["issues"],["dimension_axis_count"])
        self.assertIsNone(parsed["dimension_mm"])

    def test_size_without_unit_does_not_default_to_mm(self):
        parsed = self.parse("8 kg 50 x 40 x 30")
        self.assertEqual(parsed["issues"],["dimension_unit_required"])

    def test_double_declared_conflicting_weights_require_clarification(self):
        parsed = self.parse("8 kg and 12 lb 55×30×22 cm")
        self.assertIn("weight_g_conflict",parsed["issues"])

    def test_no_negatives_or_comma_magnitude_assumptions(self):
        self.assertIn("signed_quantity_invalid",self.parse("−8 kg")["issues"])
        self.assertIn("decimal_separator_ambiguous",self.parse("2,25 kg")["issues"])
        self.assertIn("leading_decimal_zero_required",self.parse(".25 kg")["issues"])

    def test_multiple_bags_need_a_per_piece_weight(self):
        ambiguous = self.parse("2 pieces 8 kg 50 x 40 x 30 cm")
        explicit = self.parse("2 pieces 8 kg each 50 x 40 x 30 cm")
        self.assertEqual(ambiguous["issues"],["per_piece_weight_required"])
        self.assertFalse(explicit["issues"])
        self.assertEqual(explicit["pieces"],2)
