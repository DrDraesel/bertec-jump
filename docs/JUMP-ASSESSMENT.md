# Simple jump assessment (`/jump`)

One minimal screen for the six field tests: pick the test, jump, the camera
counts, the page shows the best jump and a four-week block, save it, come back
after the cycle and see the change. The full lab screen (`/`) is unchanged.

## Flow

1. Optionally enter **height (cm)** and **mass (kg)** — they unlock jump height in
   cm and the peak-power estimate. Without them the page stays in percent of
   body height.
2. **Tap a test** (big tiles, one per jump style). The big counter then counts
   reps of that test only. Each tile always shows its own count and best.
3. **Jump.** The camera lane counts reps:
   - countermovement, squat jump, repeat hops are named by the camera itself;
   - drop jump, Abalakov and single-leg are named by the operator's tap (the
     camera has no box / arm / foot-contact cue); a confident camera name is
     never overwritten.
4. **Save assessment** → an assessment record is stored (first save = baseline).
5. **Next block** lists the focus areas, up to four exercises and the tests still
   missing; retest in about 14 days. After the next save the page shows the
   change since the first assessment (%, cm, W).

## What the numbers are

- Height: **percent of body height** from pose (camera estimate, not a force
  measurement). With height in cm: `cm = percent × height / 100`.
- Power: Sayers et al. 1999 peak-power regression
  `60.7 × jump height cm + 45.3 × mass kg − 2055` — a regression estimate on a
  young-adult reference sample, not a measurement, not a clinical norm.
- Plate jump force stays locked (`jump_testing.approved` + serial); the camera
  lane never reads force.

## Plan rules (`jump_eval.build_plan`)

| Observed | Focus | Exercises |
|---|---|---|
| CMJ / squat-jump ratio < 110 % | Reactive strength | pogo hops, CMJs, 20 cm depth jumps |
| Repeat jump fewer than 6 hops | Repeat hops | hop sets |
| Single-leg asymmetry > 10 % (when sides are known) | Left / right | split squats, single-leg hops |
| Abalakov not higher than CMJ | Arm swing | CMJ with arm swing |
| Nothing flagged | Maintenance | back squat, CMJs, pogo hops |
| Tests not recorded | listed under **Still to record** | — |

Thresholds are coaching heuristics; the note on the page says the block is
general training suggestion, not medical advice. Missing tests are listed, never
assumed.

## Plausibility guards (real camera streams)

`CameraJumpTracker` drops frames whose full pose spans less than 15 % of the
frame height, whose `trunk_y / body_height` leaves 0.2–1.2, whose body-height
scale jumps more than 20 % between frames, and it discards any rep taller than
35 % of body height. Without them a partial pose (body_height_norm ≈ 0.03) made
`trunk_y / body_height` explode and produced 40 bogus "repeat jumps" in 15 s.

## API

- `GET /jump` — the page (static `jump-simple.html` + `jump-simple.js/css`).
- `GET /api/jump/simple` — catalog, camera state, subject, current assessment,
  baseline, latest, change, plan.
- `POST /api/jump/simple/subject {height_cm, mass_kg}`
- `POST /api/jump/simple/select {test | null}` — operator test for camera reps.
- `POST /api/jump/simple/reset` — clears counts (keeps subject).
- `POST /api/jump/simple/save {label?}` — stores an assessment; 400 when no rep
  was recorded yet.

Assessment records live in `<data_dir>/jump_assessments.json`; the first record
is the baseline for `change`.

## Tests

`tests/test_jump_eval.py`, `tests/test_jump_camera.py` (selection + guards),
`tests/test_jump_simple_api.py` (page, subject scaling, select, save/baseline,
reset, plate lock). Full suite: 1183 OK.
