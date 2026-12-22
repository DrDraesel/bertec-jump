"""API tests for the minimal jump assessment page (/jump + /api/jump/simple)."""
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


def cmj_seq():
    return ([0.5] * 30 + ramp(0.5, 0.53, 7) + ramp(0.53, 0.42, 9)
            + ramp(0.42, 0.5, 8) + [0.5] * 30)


def frames_for(seq, t0_ms=0):
    out, t_ms = [], t0_ms
    for i, pos in enumerate(seq):
        out.append({'frame_id': i, 't_mono_ms': t_ms, 'pose_found': True, 'fps': FPS,
                    'metrics': {'trunk_y': pos * BODY, 'body_height_norm': BODY}})
        t_ms += int(round(1000.0 / FPS))
    return out, t_ms


class JumpSimpleApiTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(create_app, 'FastAPI application missing')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.client = TestClient(create_app(data_dir=Path(self.tmp.name), auto_connect=False),
                                 base_url='http://127.0.0.1:8765')
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.acq = self.client.app.state.acquisition
        self.t_ms = 0

    def feed(self, seq=None):
        frames, self.t_ms = frames_for(seq or cmj_seq(), self.t_ms)
        self.acq.vision.drain_frames = lambda: frames
        self.acq._drain_vision_frames()

    def test_page_is_served_with_the_minimal_ids(self):
        page = self.client.get('/jump')
        self.assertEqual(page.status_code, 200)
        for token in ('Jump assessment', 'id="tests"', 'id="live-count"', 'id="plan-exercises"',
                      '/static/jump-simple.js'):
            self.assertIn(token, page.text)

    def test_simple_payload_shape(self):
        data = self.client.get('/api/jump/simple').json()
        self.assertTrue(data['ok'])
        self.assertEqual([t['id'] for t in data['catalog']],
                         ['drop_jump', 'squat_jump', 'cmj', 'abalakov', 'single_leg', 'repeat_jump'])
        self.assertEqual(data['camera']['reps'], 0)
        self.assertIsNone(data['selected'])
        self.assertIsNone(data['baseline'])
        self.assertEqual(data['plan']['note'], 'Record at least one jump to get a plan.')
        self.assertFalse(data['jump_enabled'])
        self.assertIn('BP5046', data['safety'])

    def test_subject_scales_cm_and_power(self):
        response = self.client.post('/api/jump/simple/subject', json={'height_cm': 180, 'mass_kg': 75})
        self.assertEqual(response.json()['subject'], {'height_cm': 180.0, 'mass_kg': 75.0})
        self.feed()
        data = self.client.get('/api/jump/simple').json()
        cmj = data['current']['tests']['cmj']
        self.assertGreater(cmj['best_pct_body'], 7.0)
        self.assertEqual(cmj['best_cm'], round(cmj['best_pct_body'] * 180 / 100, 1))
        self.assertEqual(cmj['power_w'], round(60.7 * cmj['best_cm'] + 45.3 * 75 - 2055))
        bad = self.client.post('/api/jump/simple/subject', json={'height_cm': -5, 'mass_kg': 'x'})
        self.assertEqual(bad.json()['subject'], {'height_cm': None, 'mass_kg': None})

    def test_selecting_a_test_counts_and_persists(self):
        sel = self.client.post('/api/jump/simple/select', json={'test': 'single_leg'})
        self.assertEqual(sel.json()['selected'], 'single_leg')
        self.feed()
        data = self.client.get('/api/jump/simple').json()
        self.assertEqual(data['camera']['counts'], {'single_leg': 1})
        self.feed()
        data = self.client.get('/api/jump/simple').json()
        self.assertEqual(data['camera']['counts'], {'single_leg': 2})
        cleared = self.client.post('/api/jump/simple/select', json={'test': None})
        self.assertIsNone(cleared.json()['selected'])
        bogus = self.client.post('/api/jump/simple/select', json={'test': 'moon_jump'})
        self.assertIsNone(bogus.json()['selected'])

    def test_save_requires_a_rep_then_becomes_the_baseline(self):
        empty = self.client.post('/api/jump/simple/save', json={})
        self.assertEqual(empty.status_code, 400)
        self.feed()
        first = self.client.post('/api/jump/simple/save', json={'label': 'intake'})
        self.assertEqual(first.status_code, 200)
        body = first.json()
        self.assertEqual(body['saved_count'], 1)
        self.assertEqual(body['saved']['label'], 'intake')
        self.assertIsNone(body['baseline'])
        self.assertEqual(body['change'], {})
        self.feed()
        second = self.client.post('/api/jump/simple/save', json={})
        body2 = second.json()
        self.assertEqual(body2['saved_count'], 2)
        self.assertEqual(body2['baseline']['id'], body['saved']['id'])
        self.assertIn('cmj', body2['change'])
        data = self.client.get('/api/jump/simple').json()
        self.assertEqual(data['baseline']['id'], body['saved']['id'])
        self.assertEqual(data['latest']['id'], body2['saved']['id'])
        self.assertTrue((Path(self.tmp.name) / 'jump_assessments.json').exists())
        plan = data['plan']
        self.assertTrue(plan['exercises'])
        self.assertEqual(plan['note'].split('.')[0], 'General training suggestions, not medical advice')

    def test_reset_clears_counts_but_keeps_subject(self):
        self.client.post('/api/jump/simple/subject', json={'height_cm': 175, 'mass_kg': 70})
        self.feed()
        self.assertGreater(self.client.get('/api/jump/simple').json()['camera']['reps'], 0)
        self.acq.vision.drain_frames = lambda: []
        reset = self.client.post('/api/jump/simple/reset', json={})
        self.assertTrue(reset.json()['ok'])
        data = self.client.get('/api/jump/simple').json()
        self.assertEqual(data['camera']['reps'], 0)
        self.assertEqual(data['subject']['height_cm'], 175.0)

    def test_plate_jump_lock_is_untouched(self):
        self.feed()
        self.client.post('/api/jump/simple/save', json={})
        data = self.client.get('/api/jump/simple').json()
        self.assertFalse(data['jump_enabled'])
        snap = self.client.get('/api/status').json()
        self.assertFalse(snap['safety']['jump_enabled'])


if __name__ == '__main__':
    unittest.main()
