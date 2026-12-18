"""API + service tests for the six jump tests and the camera jump tracker."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient

try:
    from app import create_app
except ImportError:                     # pragma: no cover
    create_app = None

FPS = 30.0
BODY = 0.6


def ramp(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)] if n > 1 else [b]


def frames_for(seq, t0_ms=0):
    out = []
    t_ms = t0_ms
    for i, pos in enumerate(seq):
        out.append({'frame_id': i, 't_mono_ms': t_ms, 'pose_found': True, 'fps': FPS,
                    'metrics': {'trunk_y': pos * BODY, 'body_height_norm': BODY}})
        t_ms += int(round(1000.0 / FPS))
    return out


class JumpApiTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(create_app, 'FastAPI application missing')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.client = TestClient(create_app(data_dir=Path(self.tmp.name), auto_connect=False),
                                 base_url='http://127.0.0.1:8765')
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_catalog_lists_six_tests_and_lock_state(self):
        response = self.client.get('/api/jump/types')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['ok'])
        self.assertEqual([t['id'] for t in data['types']],
                         ['drop_jump', 'squat_jump', 'cmj', 'abalakov', 'single_leg', 'repeat_jump'])
        self.assertFalse(data['jump_enabled'])
        self.assertIn('BP5046', data['safety'])
        for entry in data['types']:
            self.assertTrue(entry['cue'] and entry['tells'])
            self.assertTrue(entry['metrics'])

    def test_camera_state_and_reset_routes(self):
        response = self.client.get('/api/jump/camera')
        self.assertEqual(response.status_code, 200)
        state = response.json()['jump_camera']
        self.assertTrue(state['available'])
        self.assertEqual(state['source'], 'camera')
        self.assertEqual(state['reps'], 0)
        reset = self.client.post('/api/jump/camera/reset')
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(reset.json()['jump_camera']['reps'], 0)

    def test_snapshot_carries_jump_camera_without_touching_the_plate_lock(self):
        snap = self.client.get('/api/status').json()
        self.assertIn('jump_camera', snap)
        self.assertFalse(snap['safety']['jump_enabled'])
        self.assertEqual(snap['jump_camera']['reps'], 0)

    def test_drained_pose_frames_produce_a_named_rep(self):
        acq = self.client.app.state.acquisition
        seq = ([0.5] * 30 + ramp(0.5, 0.53, 7) + ramp(0.53, 0.42, 9)
               + ramp(0.42, 0.5, 8) + [0.5] * 30)
        acq.vision.drain_frames = lambda: frames_for(seq)
        acq._drain_vision_frames()
        state = acq.jump_camera_state()
        self.assertEqual(state['reps'], 1)
        self.assertEqual(state['last'][0]['type'], 'cmj')
        self.assertGreater(state['last'][0]['height_pct_body'], 5.0)
        # plate jump metrics remain locked whatever the camera saw
        self.assertFalse(acq.jump_enabled)

    def test_frames_without_trunk_y_are_ignored(self):
        acq = self.client.app.state.acquisition
        acq.vision.drain_frames = lambda: [
            {'frame_id': 0, 't_mono_ms': 0, 'pose_found': True, 'fps': FPS, 'metrics': {}},
            {'frame_id': 1, 't_mono_ms': 33, 'pose_found': False, 'fps': FPS, 'metrics': {}},
        ]
        acq._drain_vision_frames()
        state = acq.jump_camera_state()
        self.assertEqual(state['reps'], 0)
        self.assertEqual(state.get('counts') or {}, {})
        # a later valid stream still tracks
        acq.vision.drain_frames = lambda: frames_for(
            [0.5] * 20 + ramp(0.5, 0.53, 7) + ramp(0.53, 0.42, 9) + ramp(0.42, 0.5, 8) + [0.5] * 20,
            t0_ms=100000)
        acq._drain_vision_frames()
        self.assertEqual(acq.jump_camera_state()['reps'], 1)


if __name__ == '__main__':
    unittest.main()
