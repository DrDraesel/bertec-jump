"""Camera-only jump rep tracking and jump-type naming (no plate, no impact).

Feed it the pose stream's trunk height (``trunk_y``, normalised image coords,
y growing downward) and ``body_height_norm``.  A rep is a rise of the trunk by
at least ``RISE_ON`` body heights followed by a return to standing.  Heights
are reported in percent of body height - this is a pose estimate, not a plate
measurement, and it assumes the camera sees the whole body with little
perspective error.  The plate remains the only force measurement.

What the camera can name (see ``jump_types.classify``): countermovement jump,
squat jump (long hold at the bottom) and repeat hops.  Drop jump, Abalakov and
single-leg are NOT named from this stream - the camera lane has no box, arm or
foot-contact metric - so ``classify`` is called without those cues and an
ambiguous rep stays unclassified.  The operator-selected test is the authority.
"""
import math
from collections import deque

import jump_types

RISE_ON = 0.04          # body heights the trunk must rise to open a rep
LAND_FRAC = 0.25        # return to within 25 % of RISE_ON below baseline = landed
DIP_MIN = 0.02          # body heights of downward dip that count as a countermovement
HOLD_BAND = 0.01        # body heights around the bottom that count as a hold
HOLD_S = 0.5            # hold at the bottom that names a squat jump (jump_types.PAUSE_S)
REPEAT_GAP_S = 0.9      # next takeoff within this gap = a hop in the same set
REP_TIMEOUT_S = 2.5     # a rep that never lands is dropped after this
HISTORY_S = 2.5         # pre-takeoff history kept for the dip / hold measures
MAX_REPS = 40
# plausibility guards for a real camera stream (partial poses produce absurd
# ratios: body_height_norm near 0 makes trunk_y / body_height explode)
MIN_BODY_H = 0.15       # full-body pose must span at least 15 % of frame height
MIN_POS = 0.2           # trunk_y / body_height: plausible band for a standing body
MAX_POS = 1.2
MAX_JUMP_FRAC = 0.35    # no human jump exceeds 35 % of body height
MAX_SCALE_STEP = 0.20   # per-frame relative change of body height = tracking glitch

#: tests the camera can name on its own from pose cues (see jump_types.classify)
CAMERA_NAMEABLE = ('cmj', 'squat_jump', 'repeat_jump')


class CameraJumpTracker:
    def __init__(self, height_cm=None, max_reps=MAX_REPS, selected=None):
        self.height_cm = height_cm if _positive(height_cm) else None
        self.max_reps = int(max_reps)
        self.selected = selected if selected in jump_types.BY_ID else None
        self.reps = deque(maxlen=self.max_reps)
        self.reset()

    def reset(self):
        self.reps.clear()
        self.baseline = None
        self._state = 'ready'
        self._takeoff_t = None
        self._peak = None
        self._hop_streak = 0
        self._last_rep_t = None
        self._last_pose_t = None
        self._last_body_h = None
        self._history = deque()

    # -- helpers ---------------------------------------------------------- #
    def _pos(self, trunk_y, body_height):
        return float(trunk_y) / float(body_height)

    def _clean(self, t, pose_found, trunk_y, body_height):
        if not pose_found:
            return False
        try:
            values = (float(t), float(trunk_y), float(body_height))
        except (TypeError, ValueError):
            return False
        return all(math.isfinite(v) for v in values) and MIN_BODY_H <= values[2] <= 1.0

    def _bottom(self, takeoff_t):
        """(dip, hold_s) from the history window before takeoff.

        hold_s is the duration of the contiguous run of samples that sit inside
        HOLD_BAND of the deepest point - a squat-jump pause is a long run, a
        countermovement touches the bottom for one or two frames.
        """
        window = sorted(item for item in self._history if takeoff_t - item[0] <= HISTORY_S)
        if not window:
            return 0.0, 0.0
        positions = [p for _, p in window]
        bottom_pos = max(positions)
        base = self.baseline if self.baseline is not None else bottom_pos
        dip = bottom_pos - base
        band = [abs(p - bottom_pos) <= HOLD_BAND for p in positions]
        i = positions.index(bottom_pos)
        start = end = i
        while start - 1 >= 0 and band[start - 1]:
            start -= 1
        while end + 1 < len(positions) and band[end + 1]:
            end += 1
        return dip, window[end][0] - window[start][0]

    # -- main ------------------------------------------------------------- #
    def feed(self, t, pose_found, trunk_y, body_height):
        """Consume one pose frame; returns state snapshot."""
        if not self._clean(t, pose_found, trunk_y, body_height):
            self._dropout(t)
            return self.state()
        t, body_h = float(t), float(body_height)
        if self._last_body_h is not None and \
                abs(body_h - self._last_body_h) / self._last_body_h > MAX_SCALE_STEP:
            # tracking scale jumped (person stepped in/out of frame) - do not
            # turn that into a rep; adopt the new scale for later frames
            self._last_body_h = body_h
            self._dropout(t)
            return self.state()
        self._last_body_h = body_h
        pos = self._pos(trunk_y, body_height)
        if not (MIN_POS <= pos <= MAX_POS):
            self._dropout(t)
            return self.state()
        if self.baseline is None:
            self.baseline = pos
            self._history.append((t, pos))
            self._last_pose_t = t
            return self.state()
        if self._state == 'ready':
            if abs(pos - self.baseline) <= RISE_ON * 0.25:
                self.baseline = 0.9 * self.baseline + 0.1 * pos
            self._history.append((t, pos))
            while self._history and t - self._history[0][0] > HISTORY_S:
                self._history.popleft()
            if pos <= self.baseline - RISE_ON:
                self._state = 'air'
                self._takeoff_t = t
                self._peak = pos
        else:  # 'air'
            self._history.append((t, pos))
            self._peak = pos if self._peak is None else min(self._peak, pos)
            if pos >= self.baseline - RISE_ON * LAND_FRAC:
                self._finish(t)
        self._last_pose_t = t
        return self.state()

    def _dropout(self, t):
        # a pose dropout longer than the rep timeout drops an open rep
        if self._state == 'air' and self._takeoff_t is not None and \
                self._last_pose_t is not None and t - self._last_pose_t > 0.5:
            self._state, self._takeoff_t, self._peak = 'ready', None, None

    def _finish(self, t):
        base = self.baseline if self.baseline is not None else 0.0
        peak = self._peak if self._peak is not None else base
        height_norm = base - peak
        if height_norm > MAX_JUMP_FRAC:
            # physically impossible height - tracking glitch, not a rep
            self._state, self._takeoff_t, self._peak = 'ready', None, None
            return
        dip, hold = self._bottom(self._takeoff_t)
        if self._last_rep_t is not None and self._takeoff_t - self._last_rep_t <= REPEAT_GAP_S:
            self._hop_streak += 1
        else:
            self._hop_streak = 1
        # a 'pause' only means something after a real dip: standing still at
        # baseline is not a squat-jump hold
        cues = {'countermovement': dip >= DIP_MIN,
                'pause_s': hold if dip >= DIP_MIN else 0.0,
                'hops': self._hop_streak}
        named = dict(jump_types.classify(cues))
        named['named_by'] = 'camera'
        if self.selected in CAMERA_NAMEABLE:
            # a camera-nameable test chosen by the operator names an ambiguous rep
            if named['type'] is None:
                named = {'type': self.selected, 'reason': 'operator-selected test', 'named_by': 'operator'}
        elif self.selected:
            # drop jump, Abalakov, single-leg: the camera has no box/arm/foot cue
            named = {'type': self.selected, 'reason': 'operator-selected test', 'named_by': 'operator'}
        height_pct = height_norm * 100.0
        rep = {
            'type': named['type'],
            'named_by': named.get('named_by', 'camera'),
            'reason': named['reason'],
            't': round(t, 3),
            'height_pct_body': round(height_pct, 2),
            'height_cm': round(height_pct / 100.0 * self.height_cm, 1) if self.height_cm else None,
            'dip_pct_body': round(max(0.0, dip) * 100.0, 2),
            'hold_s': round(hold, 2),
            'hops': self._hop_streak,
            'source': 'camera estimate (percent of body height), not plate force',
        }
        self.reps.append(rep)
        self._last_rep_t = t
        self._state, self._takeoff_t, self._peak = 'ready', None, None

    # -- output ----------------------------------------------------------- #
    def state(self):
        reps = list(self.reps)
        counts, heights = {}, {}
        for rep in reps:
            kind = rep['type']
            counts[kind or 'unclassified'] = counts.get(kind or 'unclassified', 0) + 1
            if rep['type'] and rep['height_pct_body'] > 0:
                heights.setdefault(rep['type'], []).append(rep['height_pct_body'])
        best = {k: max(v) for k, v in heights.items()}
        derived = {
            'eccentric_utilisation_pct': jump_types.eccentric_utilisation_pct(
                best.get('cmj'), best.get('squat_jump')),
            'single_leg_asymmetry_pct': None,
            'arm_swing_gain_cm': None,
        }
        return {
            'source': 'camera', 'ready': self.baseline is not None,
            'selected': self.selected, 'reps': len(reps), 'counts': counts,
            'best_height_pct_body': best, 'derived': derived,
            'last': reps[-8:],
            'note': ('camera pose estimate in percent of body height; not a force '
                     'measurement. Drop jump, Abalakov and single-leg need the '
                     'operator to pick the test.'),
        }


def _positive(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0
