"""Tests for camera-only jump rep tracking and naming."""
import unittest

import jump_camera

FPS = 30.0
BODY = 0.6          # body_height_norm value used by the synthetic stream


def ramp(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)] if n > 1 else [b]


class CameraJumpTests(unittest.TestCase):
    def run_seq(self, tracker, seq, t0=0.0):
        t = t0
        for pos in seq:
            tracker.feed(t, True, pos * BODY, BODY)
            t += 1.0 / FPS
        return t

    def test_countermovement_jump_is_named_and_measured(self):
        tr = jump_camera.CameraJumpTracker(height_cm=170.0)
        seq = ([0.5] * 30 + ramp(0.5, 0.53, 7) + ramp(0.53, 0.42, 9)
               + ramp(0.42, 0.5, 8) + [0.5] * 40)
        self.run_seq(tr, seq)
        st = tr.state()
        self.assertEqual(st['reps'], 1)
        self.assertEqual(st['last'][0]['type'], 'cmj')
        self.assertAlmostEqual(st['last'][0]['height_pct_body'], 8.0, delta=0.3)
        self.assertAlmostEqual(st['last'][0]['height_cm'], 13.6, delta=0.6)
        self.assertEqual(st['last'][0]['hops'], 1)
        self.assertLess(st['last'][0]['hold_s'], 0.2)

    def test_squat_jump_needs_a_pause_at_the_bottom(self):
        tr = jump_camera.CameraJumpTracker()
        seq = ([0.5] * 30 + ramp(0.5, 0.53, 7) + [0.53] * 30
               + ramp(0.53, 0.42, 9) + ramp(0.42, 0.5, 8) + [0.5] * 30)
        self.run_seq(tr, seq)
        rep = tr.state()['last'][0]
        self.assertEqual(rep['type'], 'squat_jump')
        self.assertGreaterEqual(rep['hold_s'], 0.5)

    def test_quick_hops_become_a_repeat_jump(self):
        tr = jump_camera.CameraJumpTracker()
        hop = ramp(0.5, 0.44, 5) + ramp(0.44, 0.5, 5) + [0.5] * 6
        seq = [0.5] * 30 + hop * 3 + [0.5] * 20
        self.run_seq(tr, seq)
        st = tr.state()
        self.assertEqual(st['counts'].get('repeat_jump'), 2)
        self.assertEqual(st['last'][-1]['type'], 'repeat_jump')
        self.assertEqual(st['last'][-1]['hops'], 3)

    def test_standing_only_and_pose_dropouts_never_emit_reps(self):
        tr = jump_camera.CameraJumpTracker()
        self.run_seq(tr, [0.5] * 60)
        self.assertEqual(tr.state()['reps'], 0)
        t = 2.0
        for _ in range(20):
            tr.feed(t, False, 0.3, 0.6)
            t += 1.0 / FPS
        self.assertEqual(tr.state()['reps'], 0)
        self.assertFalse(tr.state()['ready'] is False)

    def test_rep_that_never_lands_is_dropped_on_pose_loss(self):
        tr = jump_camera.CameraJumpTracker()
        t = self.run_seq(tr, [0.5] * 30 + ramp(0.5, 0.40, 10))
        self.assertEqual(tr.state()['reps'], 0)
        for _ in range(25):                 # ~0.8 s without pose
            tr.feed(t, False, 0.3, 0.6)
            t += 1.0 / FPS
        self.run_seq(tr, [0.5] * 40, t0=t)
        self.assertEqual(tr.state()['reps'], 0)

    def test_state_is_json_safe_and_marks_estimates(self):
        tr = jump_camera.CameraJumpTracker()
        self.run_seq(tr, [0.5] * 30 + ramp(0.5, 0.53, 7) + ramp(0.53, 0.42, 9)
                     + ramp(0.42, 0.5, 8) + [0.5] * 10)
        st = tr.state()
        self.assertIn('camera pose estimate', st['note'])
        self.assertIn('not plate force', st['last'][0]['source'])
        self.assertIsNone(st['derived']['single_leg_asymmetry_pct'])


if __name__ == '__main__':
    unittest.main()
