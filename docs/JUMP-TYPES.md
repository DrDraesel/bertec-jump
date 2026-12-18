# Jump types — the six field tests, and what this app actually does with them

Reference post: Metric Jump (Instagram, `metric.app`), "Six jump types, and what
each one tells you". The six tests below use the same framing. The app now
lists them (`GET /api/jump/types`), names camera-visible reps, and keeps the
plate jump lock exactly where it was.

| # | Test | Cue | What it tells you |
|---|---|---|---|
| 1 | Drop jump | Step off a 20 cm or higher box and jump for height on landing | RSI off a box: jump height / ground-contact time |
| 2 | Squat jump | Squat, pause still at the bottom, then jump without a countermovement | Power from a standstill; with a CMJ it gives the eccentric utilisation ratio |
| 3 | Countermovement jump | Dip and jump, hands on hips | Height, takeoff velocity and RSI-modified on every rep |
| 4 | Abalakov | Countermovement jump with an arm swing | What the arm swing adds over the hands-on-hips CMJ |
| 5 | Single-leg | Jump on one leg, test left and right | Left against right (asymmetry index) |
| 6 | Repeat jump | Ten consecutive hops, hands on hips | RSI over ten hops, best five scored |

## What is implemented

**`jump_types.py`** — catalog, naming rules and formulas (stdlib only).
`classify(cues)` names one rep from cues that were actually observed and
returns `type: None` with a reason when the cues do not identify a test.

**`jump_camera.py`** — `CameraJumpTracker` fed by the pose stream
(`trunk_y`, `body_height_norm`, 30–60 fps). A rep opens when the trunk rises
at least 4 % of body height above its standing baseline and closes when it
returns. Nameable from this stream:

- countermovement jump — a dip (≥2 % body height) preceded the rise, no pause
- squat jump — the bottom was held ≥0.5 s before the rise
- repeat jump — the next takeoff came within 0.9 s of the last landing (hops ≥2)

Height is reported in **percent of body height** (a camera pose estimate, not a
plate number). Drop jump, Abalakov and single-leg are **not** named from the
camera lane — there is no box, arm or foot-contact metric in the pose stream,
so the operator selects those tests. Nothing is guessed.

**Service/API/UI** — every drained pose frame feeds the tracker in
`Acquisition._drain_vision_frames`; `snapshot()['jump_camera']` carries the
state (O(1)); `GET /api/jump/types`, `GET /api/jump/camera`,
`POST /api/jump/camera/reset`; sidebar panel **07 Jump types** lists the six
tests, the lock state, and the last reps.

**Plate lock unchanged.** Jump force metrics (flight time, jump height,
takeoff velocity, power) remain behind `jump_testing.approved` + exact serial
match (`service.py` / `Analyzer(jump_enabled=False)`). The camera tracker is
pose-only and never reads force, so it does not unlock anything. If Bertec
confirms this unit for repeated jumping, the same approval then makes
`jump_types` formulas usable on plate flight times.

## Formulas (field approximations)

- jump height from flight time: `h = g·T²/8` (equal COM height at takeoff and landing assumed)
- takeoff velocity: `v = sqrt(2·g·h)`
- RSI-modified: `height / time-to-takeoff` (m/s)
- RSI: `height / contact time` (m/s)
- eccentric utilisation ratio: `CMJ height / squat-jump height × 100`
- arm-swing gain: `Abalakov height − CMJ height`
- asymmetry index: `|L−R| / max(L,R) × 100`
- repeat-jump score: mean of the best five RSI values

None of these is a diagnosis or a validated clinical threshold.

## Tests

`tests/test_jump_types.py` (catalog, naming, formulas, summary),
`tests/test_jump_camera.py` (synthetic pose streams: CMJ, squat jump, repeat
hops, dropouts), `tests/test_jump_api.py` (catalog route, camera state/reset,
snapshot, drained frames → rep). Snapshot-key tests in
`tests/test_vision_events_api.py` and `tests/test_vision_only_sessions.py`
include `jump_camera`.
