"""Tests for the six jump tests: definitions, naming rules, metric formulas."""
import math
import unittest

import jump_types as jt


class CatalogTests(unittest.TestCase):
    def test_six_tests_in_reel_order(self):
        self.assertEqual(jt.TYPE_IDS, ('drop_jump', 'squat_jump', 'cmj',
                                       'abalakov', 'single_leg', 'repeat_jump'))
        for entry in jt.JUMP_TYPES:
            self.assertTrue(entry['name'] and entry['cue'] and entry['tells'])
            self.assertTrue(entry['metrics'])

    def test_classify_specific_setups_win(self):
        self.assertEqual(jt.classify({'single_leg': True})['type'], 'single_leg')
        self.assertEqual(jt.classify({'preceded_by_drop': True, 'countermovement': True})['type'],
                         'drop_jump')
        self.assertEqual(jt.classify({'hops': 3, 'countermovement': True})['type'], 'repeat_jump')
        self.assertEqual(jt.classify({'arm_swing': True, 'countermovement': True})['type'],
                         'abalakov')

    def test_classify_squat_vs_countermovement(self):
        self.assertEqual(jt.classify({'pause_s': 1.2, 'countermovement': True})['type'],
                         'squat_jump')
        self.assertEqual(jt.classify({'pause_s': 0.05, 'countermovement': True})['type'], 'cmj')
        self.assertIsNone(jt.classify({'pause_s': 0.0})['type'])
        self.assertIsNone(jt.classify({})['type'])
        self.assertIsNone(jt.classify(None)['type'])

    def test_classify_survives_bad_values(self):
        self.assertEqual(jt.classify({'hops': 'x'})['type'], None)
        self.assertEqual(jt.classify({'pause_s': 'x', 'countermovement': True})['type'], 'cmj')


class FormulaTests(unittest.TestCase):
    def test_flight_time_height(self):
        self.assertAlmostEqual(jt.jump_height_cm_from_flight(0.5), 9.80665 * 0.25 / 8 * 100, places=6)
        self.assertAlmostEqual(jt.jump_height_cm_from_flight(0.6), 44.13, places=1)
        self.assertIsNone(jt.jump_height_cm_from_flight(0))
        self.assertIsNone(jt.jump_height_cm_from_flight(-1))

    def test_takeoff_velocity(self):
        self.assertAlmostEqual(jt.takeoff_velocity_m_s(30.0), math.sqrt(2 * 9.80665 * 0.30), places=6)
        self.assertIsNone(jt.takeoff_velocity_m_s(None))

    def test_rsi_variants(self):
        self.assertAlmostEqual(jt.rsi_modified(30.0, 0.6), 0.30 / 0.6)
        self.assertAlmostEqual(jt.rsi(30.0, 0.25), 1.2)
        self.assertIsNone(jt.rsi_modified(30.0, 0))
        self.assertIsNone(jt.rsi(None, 0.2))

    def test_derived_battery_numbers(self):
        self.assertAlmostEqual(jt.eccentric_utilisation_pct(30.0, 25.0), 120.0)
        self.assertAlmostEqual(jt.arm_swing_gain_cm(33.0, 30.0), 3.0)
        self.assertAlmostEqual(jt.asymmetry_index_pct(30.0, 24.0), 20.0)
        self.assertIsNone(jt.asymmetry_index_pct(0, 0))
        self.assertIsNone(jt.asymmetry_index_pct(None, 24.0))
        self.assertAlmostEqual(jt.best_of([1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0], 5), 3.0)
        self.assertIsNone(jt.best_of([]))


class SummaryTests(unittest.TestCase):
    def test_summary_derives_battery_ratios(self):
        reps = [
            {'type': 'cmj', 'height_cm': 30.0},
            {'type': 'cmj', 'height_cm': 32.0},
            {'type': 'squat_jump', 'height_cm': 25.0},
            {'type': 'abalakov', 'height_cm': 35.0},
            {'type': 'repeat_jump', 'rsi': 1.4},
            {'type': 'repeat_jump', 'rsi': 1.9},
            {'type': 'repeat_jump', 'rsi': 2.2},
            {'type': 'single_leg', 'height_cm': 20.0, 'side': 'left'},
            {'type': 'single_leg', 'height_cm': 16.0, 'side': 'right'},
            {'type': None, 'height_cm': 99.0},
            {'type': 'bogus', 'height_cm': 99.0},
        ]
        out = jt.summary(reps)
        self.assertEqual(out['reps'], 11)
        self.assertEqual(out['unclassified'], 2)
        self.assertEqual(out['counts']['cmj'], 2)
        self.assertEqual(out['best_height_cm']['cmj'], 32.0)
        self.assertAlmostEqual(out['derived']['eccentric_utilisation_pct'], 128.0)
        self.assertAlmostEqual(out['derived']['arm_swing_gain_cm'], 3.0)
        self.assertAlmostEqual(out['derived']['repeat_best5_rsi'], (2.2 + 1.9 + 1.4) / 3)
        self.assertAlmostEqual(out['derived']['single_leg_asymmetry_pct'], 20.0)

    def test_summary_empty_and_partial(self):
        out = jt.summary([])
        self.assertEqual(out['reps'], 0)
        self.assertIsNone(out['derived']['eccentric_utilisation_pct'])
        only_cmj = jt.summary([{'type': 'cmj', 'height_cm': 30.0}])
        self.assertIsNone(only_cmj['derived']['eccentric_utilisation_pct'])
        self.assertIsNone(only_cmj['derived']['repeat_best5_rsi'])


if __name__ == '__main__':
    unittest.main()
