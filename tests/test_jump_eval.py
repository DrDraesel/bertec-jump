"""Tests for jump_eval: scaling, Sayers power, plan rules, assessment store."""
import tempfile
import unittest
from pathlib import Path

import jump_eval


class ScalingTests(unittest.TestCase):
    def test_height_cm_and_sayers(self):
        self.assertEqual(jump_eval.jump_height_cm(8.0, 180), 14.4)
        self.assertIsNone(jump_eval.jump_height_cm(8.0, None))
        self.assertIsNone(jump_eval.jump_height_cm(0, 180))
        # 60.7*30 + 45.3*75 - 2055 = 3163.5
        self.assertEqual(jump_eval.sayers_peak_power_w(30, 75), 3164.0)
        self.assertIsNone(jump_eval.sayers_peak_power_w(30, None))
        self.assertIsNone(jump_eval.sayers_peak_power_w(None, 75))
        self.assertIsNone(jump_eval.sayers_peak_power_w(1, 20))     # negative -> None


class AssessmentTests(unittest.TestCase):
    def state(self):
        return {'counts': {'cmj': 3, 'squat_jump': 2},
                'best_height_pct_body': {'cmj': 8.0, 'squat_jump': 7.0},
                'derived': {'eccentric_utilisation_pct': 114.3,
                            'single_leg_asymmetry_pct': None,
                            'arm_swing_gain_cm': None}}

    def test_build_scales_cm_and_power(self):
        record = jump_eval.build_assessment(self.state(), {'height_cm': 180, 'mass_kg': 75})
        cmj = record['tests']['cmj']
        self.assertEqual(cmj['reps'], 3)
        self.assertEqual(cmj['best_pct_body'], 8.0)
        self.assertEqual(cmj['best_cm'], 14.4)
        # 60.7*14.4 + 45.3*75 - 2055 = 2216.6
        self.assertEqual(cmj['power_w'], 2217.0)
        self.assertEqual(record['source'], 'camera')
        self.assertTrue(record['id'] and record['ts'])

    def test_build_without_subject_keeps_pct_only(self):
        record = jump_eval.build_assessment(self.state(), None)
        cmj = record['tests']['cmj']
        self.assertEqual(cmj['best_pct_body'], 8.0)
        self.assertIsNone(cmj['best_cm'])
        self.assertIsNone(cmj['power_w'])

    def test_empty_tests_are_omitted(self):
        record = jump_eval.build_assessment({'counts': {}, 'best_height_pct_body': {}}, None)
        self.assertEqual(record['tests'], {})

    def test_change_vs_reports_only_shared_values(self):
        base = jump_eval.build_assessment(self.state(), {'height_cm': 180, 'mass_kg': 75})
        now = jump_eval.build_assessment(
            {'counts': {'cmj': 4}, 'best_height_pct_body': {'cmj': 9.0}}, {'height_cm': 180, 'mass_kg': 75})
        change = jump_eval.change_vs(now, base)
        self.assertEqual(change['cmj']['best_pct_body'], 1.0)
        self.assertEqual(change['cmj']['reps'], 1.0)
        self.assertAlmostEqual(change['cmj']['best_cm'], 1.8, places=1)
        self.assertNotIn('squat_jump', change)
        self.assertEqual(jump_eval.change_vs(now, None), {})


class PlanTests(unittest.TestCase):
    def test_no_data_prompts_for_a_jump(self):
        plan = jump_eval.build_plan({'tests': {}})
        self.assertEqual(plan['note'], jump_eval.PLAN_EMPTY)
        self.assertEqual(plan['exercises'], [])
        self.assertEqual(plan['retest_in_days'], 14)

    def test_low_eue_drives_reactive_block_and_lists_missing_tests(self):
        plan = jump_eval.build_plan({
            'tests': {'cmj': {'reps': 3, 'best_pct_body': 7.0},
                      'squat_jump': {'reps': 3, 'best_pct_body': 7.0}},
            'derived': {'eccentric_utilisation_pct': 100.0}})
        self.assertEqual(plan['focus'][0]['area'], 'Reactive strength')
        names = [ex['name'] for ex in plan['exercises']]
        self.assertIn('Pogo hops', names)
        self.assertIn('Depth jump, 20 cm box', names)
        self.assertTrue(any('Repeat jump' in item for item in plan['to_complete']))
        self.assertTrue(any('Single-leg' in item for item in plan['to_complete']))

    def test_good_eue_is_reported_not_flagged(self):
        plan = jump_eval.build_plan({
            'tests': {'cmj': {'reps': 3, 'best_pct_body': 8.0},
                      'squat_jump': {'reps': 3, 'best_pct_body': 7.0},
                      'single_leg': {'reps': 2, 'best_pct_body': 6.0},
                      'repeat_jump': {'reps': 8, 'best_pct_body': 5.0}},
            'derived': {'eccentric_utilisation_pct': 114.3}})
        self.assertEqual(plan['focus'][0]['area'], 'Reactive strength')
        self.assertIn('in range', plan['focus'][0]['finding'])
        self.assertEqual(plan['exercises'][0]['name'], 'Back squat')
        self.assertEqual(plan['to_complete'], [])

    def test_incomplete_repeat_and_asymmetry_and_arms_are_flagged(self):
        plan = jump_eval.build_plan({
            'tests': {'repeat_jump': {'reps': 3, 'best_pct_body': 5.0},
                      'single_leg': {'reps': 2, 'best_pct_body': 6.0}},
            'derived': {'single_leg_asymmetry_pct': 14.0,
                        'arm_swing_gain_cm': -0.4,
                        'eccentric_utilisation_pct': None}})
        areas = [f['area'] for f in plan['focus']]
        self.assertIn('Repeat hops', areas)
        self.assertIn('Left / right', areas)
        self.assertIn('Arm swing', areas)
        names = [ex['name'] for ex in plan['exercises']]
        self.assertTrue(any('Hop set' in n for n in names))
        self.assertTrue(any('split squat' in n.lower() for n in names))
        self.assertTrue(any('arm swing' in n for n in names))
        self.assertLessEqual(len(plan['exercises']), 4)


class StoreTests(unittest.TestCase):
    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(jump_eval.load_assessments(tmp), [])
            one = {'id': 'a', 'tests': {'cmj': {'reps': 1}}}
            two = {'id': 'b', 'tests': {'cmj': {'reps': 2}}}
            jump_eval.save_assessment(tmp, one)
            jump_eval.save_assessment(tmp, two)
            rows = jump_eval.load_assessments(tmp)
            self.assertEqual([r['id'] for r in rows], ['a', 'b'])
            self.assertEqual(rows[0], one)
            self.assertTrue((Path(tmp) / jump_eval.ASSESSMENTS_FILE).exists())

    def test_corrupt_file_reads_as_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / jump_eval.ASSESSMENTS_FILE).write_text('{not json', encoding='utf-8')
            self.assertEqual(jump_eval.load_assessments(tmp), [])
            jump_eval.save_assessment(tmp, {'id': 'c', 'tests': {}})
            self.assertEqual(len(jump_eval.load_assessments(tmp)), 1)


if __name__ == '__main__':
    unittest.main()
