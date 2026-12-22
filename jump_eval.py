"""Simple jump assessment: subject scaling, power estimate, plan, stored baselines.

Stdlib only.  Everything here works on the camera-lane numbers (percent of body
height, rep counts).  Nothing measured on the plate is invented: the plate jump
lock stays in service.py and this module never reads force.

* height in cm   = percent-of-body-height x the subject's stated height
* power estimate = Sayers et al. 1999 (CMJ peak power, W):
                   60.7 x jump height (cm) + 45.3 x body mass (kg) - 2055
  It is a regression estimate on a young-adult reference sample, not a
  measurement and not a clinical norm.
* plan            = simple coaching rules on the battery numbers that were
                    actually observed; missing tests are listed as "to complete"
                    rather than guessed.
* store           = JSON list under <data_dir>/jump_assessments.json; the first
                    saved assessment is the baseline for later cycles.
"""
import datetime as _dt
import json
import math
import os
import tempfile
from pathlib import Path

import jump_types

RETEST_DAYS = 14
ASSESSMENTS_FILE = 'jump_assessments.json'

# Coaching flags - heuristics to steer the next block, not clinical thresholds.
EUE_LOW_PCT = 110.0            # CMJ / squat-jump height below this = reactive focus
ASYMMETRY_FLAG_PCT = 10.0      # left-right difference worth a unilateral block
REPEAT_MIN_HOPS = 6            # fewer hops than this = incomplete repeat test

SAYERS_A, SAYERS_B, SAYERS_C = 60.7, 45.3, 2055.0

PLAN_NOTE = ('General training suggestions, not medical advice. Retest under the '
             'same conditions (same camera, distance, shoes, warm-up).')
PLAN_EMPTY = 'Record at least one jump to get a plan.'


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _positive(v):
    return _finite(v) and v > 0


# --------------------------------------------------------------------------- #
# Scaling and power
# --------------------------------------------------------------------------- #

def jump_height_cm(pct_body, height_cm):
    """Percent of body height -> cm using the subject's stated height."""
    if not _positive(pct_body) or not _positive(height_cm):
        return None
    return round(float(pct_body) / 100.0 * float(height_cm), 1)


def sayers_peak_power_w(jump_height_cm, mass_kg):
    """Sayers et al. 1999 CMJ peak-power regression (W); None without both inputs."""
    if not _positive(jump_height_cm) or not _positive(mass_kg):
        return None
    watts = SAYERS_A * float(jump_height_cm) + SAYERS_B * float(mass_kg) - SAYERS_C
    return round(watts, 0) if watts > 0 else None


# --------------------------------------------------------------------------- #
# Assessment from camera state
# --------------------------------------------------------------------------- #

def build_assessment(camera_state, subject=None, label=None, now=None):
    """Turn the camera tracker state into a storable assessment record."""
    state = camera_state if isinstance(camera_state, dict) else {}
    subj = subject if isinstance(subject, dict) else {}
    height = subj.get('height_cm') if _positive(subj.get('height_cm')) else None
    mass = subj.get('mass_kg') if _positive(subj.get('mass_kg')) else None
    counts = state.get('counts') or {}
    best = state.get('best_height_pct_body') or {}
    tests = {}
    for tid in jump_types.TYPE_IDS:
        reps = int(counts.get(tid) or 0) if str(counts.get(tid) or 0).lstrip('-').isdigit() else 0
        pct = best.get(tid)
        pct = round(float(pct), 2) if _finite(pct) and pct > 0 else None
        if not reps and pct is None:
            continue
        cm = jump_height_cm(pct, height)
        tests[tid] = {
            'reps': reps,
            'best_pct_body': pct,
            'best_cm': cm,
            'power_w': sayers_peak_power_w(cm, mass),
        }
    when = now or _dt.datetime.now(_dt.timezone.utc)
    return {
        'id': when.strftime('%Y%m%dT%H%M%S'),
        'ts': when.isoformat(),
        'label': (label or '').strip()[:80] or None,
        'source': 'camera',
        'subject': {'height_cm': height, 'mass_kg': mass},
        'tests': tests,
        'derived': dict(state.get('derived') or {}),
        'counts': dict(state.get('counts') or {}),
    }


def change_vs(current, baseline):
    """Per-test deltas (current - baseline); only values present on both sides."""
    if not isinstance(current, dict) or not isinstance(baseline, dict):
        return {}
    out = {}
    cur_tests = current.get('tests') or {}
    base_tests = baseline.get('tests') or {}
    for tid in jump_types.TYPE_IDS:
        cur = cur_tests.get(tid) or {}
        base = base_tests.get(tid) or {}
        row = {}
        for key, places in (('best_pct_body', 2), ('best_cm', 1), ('power_w', 0), ('reps', 0)):
            a, b = cur.get(key), base.get(key)
            if _finite(a) and _finite(b):
                row[key] = round(float(a) - float(b), places)
        if row:
            out[tid] = row
    return out


# --------------------------------------------------------------------------- #
# Plan
# --------------------------------------------------------------------------- #

def _exercise(name, dose, why):
    return {'name': name, 'dose': dose, 'why': why}


def build_plan(assessment):
    """Simple coaching block from the recorded battery; missing tests are listed."""
    a = assessment if isinstance(assessment, dict) else {}
    tests = a.get('tests') or {}
    derived = a.get('derived') or {}

    def reps(tid):
        return int((tests.get(tid) or {}).get('reps') or 0)

    def pct(tid):
        value = (tests.get(tid) or {}).get('best_pct_body')
        return value if _finite(value) and value > 0 else None

    if not any(reps(t) for t in jump_types.TYPE_IDS):
        return {'focus': [], 'exercises': [], 'to_complete': [],
                'retest_in_days': RETEST_DAYS, 'note': PLAN_EMPTY}

    focus, exercises, todo = [], [], []

    for tid, hint in (('cmj', 'Countermovement jump - 3 reps'),
                      ('squat_jump', 'Squat jump - 3 reps'),
                      ('repeat_jump', 'Repeat jump - 6 to 10 hops')):
        if not reps(tid):
            todo.append(hint)
    if not reps('single_leg'):
        todo.append('Single-leg jump - left and right')

    # 1) reactive strength: CMJ vs squat jump
    eue = derived.get('eccentric_utilisation_pct')
    if _finite(eue) and 0 < eue < EUE_LOW_PCT:
        focus.append({'area': 'Reactive strength',
                      'finding': 'CMJ is %.0f%% of squat-jump height (under the %.0f%% guide).' % (eue, EUE_LOW_PCT)})
        exercises.append(_exercise('Pogo hops', '3 x 10, quick ground contact',
                                   'shorten the contact time'))
        exercises.append(_exercise('Countermovement jumps', '4 x 3, full rest between sets',
                                   'quality of the dip-and-jump'))
        exercises.append(_exercise('Depth jump, 20 cm box', '3 x 3, step off and rebound',
                                   'reactive use of the stretch-shortening cycle'))
    elif _finite(eue):
        focus.append({'area': 'Reactive strength',
                      'finding': 'Eccentric utilisation %.0f%% - reactive contribution in range.' % eue})

    # 2) repeat hops: unfinished set
    if reps('repeat_jump') and reps('repeat_jump') < REPEAT_MIN_HOPS:
        focus.append({'area': 'Repeat hops',
                      'finding': 'Only %d hops recorded; the test is ten.' % reps('repeat_jump')})
        exercises.append(_exercise('Hop set', '2 x 8 hops, hands on hips',
                                   'complete the ten-hop test next time'))

    # 3) left-right difference (only when a side-resolved assessment provides it)
    asym = derived.get('single_leg_asymmetry_pct')
    if _finite(asym) and asym > ASYMMETRY_FLAG_PCT:
        focus.append({'area': 'Left / right',
                      'finding': 'Single-leg height differs by %.0f%%.' % asym})
        exercises.append(_exercise('Single-leg squat / split squat', '3 x 8 per side, weaker side first',
                                   'close the left-right gap'))
        exercises.append(_exercise('Single-leg hops', '3 x 6 per side, stick each landing',
                                   'single-leg control'))

    # 4) arm swing contribution
    gain = derived.get('arm_swing_gain_cm')
    if not _finite(gain) and pct('abalakov') and pct('cmj'):
        gain = pct('abalakov') - pct('cmj')        # percent-of-height difference, same sign
    if _finite(gain) and gain <= 0:
        focus.append({'area': 'Arm swing', 'finding': 'Abalakov jump is not higher than the hands-on-hips CMJ.'})
        exercises.append(_exercise('CMJ with arm swing', '3 x 3, swing up into the jump',
                                   'use the arms to add height'))

    # 5) nothing flagged -> maintenance block
    if not exercises:
        focus.append({'area': 'Maintenance', 'finding': 'Battery within its own expected pattern.'})
        exercises.append(_exercise('Back squat', '3 x 5 at RPE 7', 'keep the strength base'))
        exercises.append(_exercise('Countermovement jumps', '3 x 5, hands on hips', 'keep jump quality'))
        exercises.append(_exercise('Pogo hops', '3 x 8', 'keep contact time short'))

    return {
        'focus': focus,
        'exercises': exercises[:4],
        'to_complete': todo[:4],
        'retest_in_days': RETEST_DAYS,
        'note': PLAN_NOTE,
    }


# --------------------------------------------------------------------------- #
# Store
# --------------------------------------------------------------------------- #

def assessments_path(data_dir):
    return Path(data_dir) / ASSESSMENTS_FILE


def load_assessments(data_dir):
    path = assessments_path(data_dir)
    try:
        rows = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return rows if isinstance(rows, list) else []


def save_assessment(data_dir, record):
    """Append one assessment record, atomically; returns the stored record."""
    path = assessments_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = load_assessments(data_dir)
    rows.append(record)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.jump-eval-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(rows, handle, indent=1)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return record
