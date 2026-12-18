"""Six jump tests: definitions, naming rules and metric formulas (stdlib only).

The six tests follow the standard field battery (also the framing of the
Metric Jump reel): drop jump, squat jump, countermovement jump (CMJ),
Abalakov, single-leg and repeat jump.  ``classify()`` names one rep from the
cues that were actually observed; it returns ``type: None`` with a reason when
the cues do not identify a test - it never guesses.  ``summary()`` turns a list
of typed reps into the battery numbers (best height per test, eccentric
utilisation ratio, arm-swing gain, repeat-jump RSI, single-leg asymmetry).

Formulas are the usual field approximations, stated where they are used:
  * jump height from flight time:  h = g*T^2/8  (equal COM height at takeoff
    and landing is assumed - a tuck, a step-off or a mat invalidate it).
  * takeoff velocity:              v = sqrt(2*g*h)
  * RSI-modified:                  height / time-to-takeoff (m/s)
  * RSI (drop jump / repeat):      height / ground-contact time (m/s)
  * eccentric utilisation ratio:   CMJ height / SJ height  (x100)
  * arm-swing gain:                Abalakov height - CMJ height
  * asymmetry index:               |L-R| / max(L,R) x 100

None of these is a diagnosis or a validated clinical threshold; they are
descriptive numbers for a qualified operator.
"""
import math

G = 9.80665

#: shortest bottom hold (s) that reads as a squat-jump pause before takeoff
PAUSE_S = 0.5

JUMP_TYPES = (
    {'id': 'drop_jump', 'name': 'Drop jump',
     'cue': 'Step off a 20 cm or higher box and jump for height on landing.',
     'tells': 'RSI off a box of 20 cm or more: jump height divided by ground-contact time.',
     'metrics': ('rsi', 'jump_height_cm', 'contact_time_ms')},
    {'id': 'squat_jump', 'name': 'Squat jump',
     'cue': 'Squat, pause still at the bottom, then jump without a countermovement.',
     'tells': 'Power from a standstill; with a CMJ it gives the eccentric utilisation ratio.',
     'metrics': ('jump_height_cm', 'rsi_modified', 'eccentric_utilisation_pct')},
    {'id': 'cmj', 'name': 'Countermovement jump',
     'cue': 'Dip and jump, hands on hips.',
     'tells': 'Height, takeoff velocity and RSI-modified on every rep.',
     'metrics': ('jump_height_cm', 'takeoff_velocity_m_s', 'rsi_modified')},
    {'id': 'abalakov', 'name': 'Abalakov jump',
     'cue': 'Countermovement jump with an arm swing.',
     'tells': 'What the arm swing adds over the hands-on-hips CMJ.',
     'metrics': ('jump_height_cm', 'arm_swing_gain_cm')},
    {'id': 'single_leg', 'name': 'Single-leg jump',
     'cue': 'Jump on one leg; test left and right.',
     'tells': 'Left against right: the asymmetry index of jump height.',
     'metrics': ('jump_height_cm', 'asymmetry_index_pct')},
    {'id': 'repeat_jump', 'name': 'Repeat jump',
     'cue': 'Ten consecutive hops, hands on hips.',
     'tells': 'RSI over ten hops, the best five scored.',
     'metrics': ('rsi', 'best5_rsi')},
)

BY_ID = {t['id']: t for t in JUMP_TYPES}
TYPE_IDS = tuple(t['id'] for t in JUMP_TYPES)


# --------------------------------------------------------------------------- #
# Naming one rep from observed cues
# --------------------------------------------------------------------------- #

def classify(cues):
    """Name one rep from its cues; returns {'type', 'reason'}.

    Cues (all optional, only the ones observed are passed):
      single_leg         bool              one foot only
      preceded_by_drop   bool              landed from a box immediately before
      hops               int               consecutive hops this rep belongs to (>=2)
      arm_swing          bool              arms swung up into the jump
      countermovement    bool              a dip preceded the push-off
      pause_s            float             hold at the bottom before push-off (s)

    Order matters: the more specific setups win (single leg, drop, repeat,
    arms), then a long bottom pause names a squat jump, else a countermovement.
    """
    c = cues if isinstance(cues, dict) else {}
    if c.get('single_leg'):
        return {'type': 'single_leg', 'reason': 'one-foot takeoff'}
    if c.get('preceded_by_drop'):
        return {'type': 'drop_jump', 'reason': 'landed from a box then jumped'}
    try:
        hops = int(c.get('hops') or 0)
    except (TypeError, ValueError):
        hops = 0
    if hops >= 2:
        return {'type': 'repeat_jump', 'reason': '%d consecutive hops' % hops}
    if c.get('arm_swing'):
        return {'type': 'abalakov', 'reason': 'countermovement with arm swing'}
    pause = c.get('pause_s')
    try:
        pause = float(pause) if pause is not None else 0.0
    except (TypeError, ValueError):
        pause = 0.0
    if pause >= PAUSE_S:
        return {'type': 'squat_jump', 'reason': 'paused %.2f s at the bottom' % pause}
    if c.get('countermovement'):
        return {'type': 'cmj', 'reason': 'dip then jump, no pause'}
    return {'type': None, 'reason': 'cues do not identify a test'}


# --------------------------------------------------------------------------- #
# Metric formulas
# --------------------------------------------------------------------------- #

def jump_height_cm_from_flight(flight_s):
    """Ballistic estimate h = g T^2 / 8, in cm, from flight time in seconds."""
    if not isinstance(flight_s, (int, float)) or not math.isfinite(flight_s) or flight_s <= 0:
        return None
    return G * flight_s * flight_s / 8.0 * 100.0


def takeoff_velocity_m_s(height_cm):
    """v = sqrt(2 g h), h in cm."""
    if not isinstance(height_cm, (int, float)) or not math.isfinite(height_cm) or height_cm <= 0:
        return None
    return math.sqrt(2.0 * G * height_cm / 100.0)


def rsi_modified(height_cm, time_to_takeoff_s):
    """Reactive strength index, modified: jump height (m) / time to takeoff (s)."""
    if not _positive(height_cm) or not _positive(time_to_takeoff_s):
        return None
    return (height_cm / 100.0) / float(time_to_takeoff_s)


def rsi(height_cm, contact_time_s):
    """Reactive strength index: jump height (m) / ground-contact time (s)."""
    if not _positive(height_cm) or not _positive(contact_time_s):
        return None
    return (height_cm / 100.0) / float(contact_time_s)


def eccentric_utilisation_pct(cmj_cm, squat_cm):
    """CMJ height / squat-jump height, percent (the eccentric utilisation ratio)."""
    if not _positive(cmj_cm) or not _positive(squat_cm):
        return None
    return 100.0 * float(cmj_cm) / float(squat_cm)


def arm_swing_gain_cm(abalakov_cm, cmj_cm):
    """Abalakov height minus hands-on-hips CMJ height (may be negative)."""
    if not _finite(abalakov_cm) or not _finite(cmj_cm):
        return None
    return float(abalakov_cm) - float(cmj_cm)


def asymmetry_index_pct(left, right):
    """|L-R| / max(L,R) x 100; None unless both sides are positive."""
    if not _positive(left) and not _positive(right):
        return None
    if not (_finite(left) and _finite(right)):
        return None
    highest = max(float(left), float(right))
    if highest <= 0:
        return None
    return abs(float(left) - float(right)) / highest * 100.0


def best_of(values, n=5):
    """Mean of the n best finite values (repeat-jump RSI: the best five scored)."""
    clean = [float(v) for v in (values or []) if _finite(v)]
    if not clean:
        return None
    clean.sort(reverse=True)
    return sum(clean[:n]) / len(clean[:n])


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _positive(v):
    return _finite(v) and v > 0


# --------------------------------------------------------------------------- #
# Battery summary
# --------------------------------------------------------------------------- #

def summary(reps):
    """Aggregate typed reps: counts, best height per test and the derived ratios.

    ``reps`` items: {'type': id|None, 'height_cm': float|None, 'rsi': float|None,
    'side': 'left'|'right'|None}.  Unknown or untyped reps are counted, never
    silently converted.
    """
    out = {'counts': {}, 'best_height_cm': {}, 'derived': {}, 'reps': 0, 'unclassified': 0}
    heights, rsis = {}, []
    for rep in reps or []:
        if not isinstance(rep, dict):
            continue
        out['reps'] += 1
        kind = rep.get('type')
        if kind not in BY_ID:
            out['unclassified'] += 1
            continue
        out['counts'][kind] = out['counts'].get(kind, 0) + 1
        h, r = rep.get('height_cm'), rep.get('rsi')
        if _positive(h):
            heights.setdefault(kind, []).append(h)
            out['best_height_cm'][kind] = max(heights[kind])
        if _positive(r):
            rsis.append(r)
    d = out['derived']
    d['eccentric_utilisation_pct'] = eccentric_utilisation_pct(
        out['best_height_cm'].get('cmj'), out['best_height_cm'].get('squat_jump'))
    d['arm_swing_gain_cm'] = arm_swing_gain_cm(
        out['best_height_cm'].get('abalakov'), out['best_height_cm'].get('cmj'))
    d['repeat_best5_rsi'] = best_of(rsis, 5) if out['counts'].get('repeat_jump') else None
    single = [rep for rep in reps or [] if isinstance(rep, dict) and rep.get('type') == 'single_leg']
    left = max([rep.get('height_cm') or 0 for rep in single if rep.get('side') == 'left'] or [0])
    right = max([rep.get('height_cm') or 0 for rep in single if rep.get('side') == 'right'] or [0])
    d['single_leg_asymmetry_pct'] = asymmetry_index_pct(left or None, right or None)
    return out
