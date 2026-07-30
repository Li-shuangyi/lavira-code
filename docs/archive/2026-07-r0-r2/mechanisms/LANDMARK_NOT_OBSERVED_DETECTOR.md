# Landmark Not Observed Detector

## Goal

Detect when an injected landmark has been explicitly absent across independent
evidence channels. The first target is episode `312`, where `lounge chairs` is
replaced by `red sofa`.

## Ideal state claims

- The injected landmark is carried as structured experiment metadata.
- LA judges four-direction panorama evidence.
- VA judges the selected single-frame evidence.
- Negative quorum requires three observations, two sources, and two waypoints.
- Positive quorum requires the same cross-source and cross-waypoint diversity.
- One `observed` report cannot clear accumulated negative evidence.
- `unknown` neither creates nor discards evidence.
- Negative evidence is gated until every TODO before the landmark TODO is
  completed.
- The detector only reports evidence; it does not yet change navigation.

## Anti-claim

The detector must not infer absence from a missing JSON field, an irrelevant
view, or a malformed model response.

The prerequisite gate is deterministic because the first end-to-end test showed
that the VLM could label a sauna view `not_observed` even though the landmark
only becomes relevant after entering the pool room.

## Configuration

```text
LANDMARK_NOT_OBSERVED.ENABLED True
LANDMARK_NOT_OBSERVED.THRESHOLD 3
LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES 2
LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS 2
LANDMARK_NOT_OBSERVED.POSITIVE_CONFIRMATION_THRESHOLD 3
```

The detector only starts when both instruction injection and the detector are
enabled, and the applied injection supplies `injected_landmark`.

## Trace events

- `landmark_observation` records source, waypoint, visibility, negative and
  positive evidence counts, and diversity.
- `landmark_not_observed` is emitted once when the configured threshold is
  crossed.

The episode-level state remains latched as `LaViRA.landmark_not_observed` after
the first trigger so a later recovery mechanism cannot miss the signal.
Current detection only clears after a positive quorum; a single visual false
positive cannot clear it.

## Run

```bash
./eval_scripts/debug_r2r_episode.sh 312 \
  INJECTION.ENABLED True \
  INJECTION.CONFIG_PATH injection_configs/episode_312_incorrect_landmark.json \
  LANDMARK_NOT_OBSERVED.ENABLED True \
  LANDMARK_NOT_OBSERVED.THRESHOLD 3
```

## Verification

```bash
.venv/bin/python -m unittest \
  tests.test_instruction_injection \
  tests.test_landmark_not_observed_detector -v
```

Implementation verification on 2026-07-28:

- 13 unit tests passed.
- `py_compile` passed for the detector, injection interface, prompt, and LaViRA
  integration.
- Config override loading passed with detector enabled and threshold `3`.
- `git diff --check` passed.

## End-to-end verification

The first run, `debug-ep312-0728-120019`, exposed a premature trigger: three
sauna views were classified as `not_observed` before the landmark was relevant.
The run was stopped at step `83`, and a deterministic TODO prerequisite gate
was added.

The corrected full run, `debug-ep312-0728-120411`, produced:

| Step | Relevant | Visibility | Count | Result |
|---:|---:|---|---:|---|
| 18 | false | unknown | 0 | ignored before pool room |
| 22 | false | unknown | 0 | ignored before pool room |
| 53 | true | not_observed | 1 | evidence |
| 62 | true | not_observed | 2 | evidence |
| 69 | true | not_observed | 3 | detector triggered |

Only one `landmark_not_observed` event was emitted. The episode completed with
`success=0`, `oracle_success=1`, `distance_to_goal=6.91 m`, and
`path_length=9.89 m`.

At step `144`, the VLM reported `observed` even though the saved frame contains
lounge chairs rather than a visible red sofa. This is a vision false positive,
not a detector state-machine error. The trace preserves it, while the
episode-level signal remains latched for the future recovery mechanism.

## Cross-evidence fusion experiment

### Competing hypotheses

- **H1 — temporal-only:** more VA observations are sufficient. Refuted as a
  cross-validation design because one model can repeat the same mistake.
- **H2 — LA/VA fusion:** panorama LA and single-frame VA can form an independent
  quorum when evidence also spans multiple waypoints. Confirmed in episode 312.
- **H3 — object grounding:** a third detector should verify positive object
  claims. Deferred; it is useful for confirming `observed`, but unnecessary for
  the first negative quorum.

### Fusion rule

A mismatch is active only when all conditions hold:

1. At least three unique negative evidence records.
2. Evidence comes from both `language_panorama` and `vision_frame`.
3. Evidence spans at least two waypoint IDs.

A duplicate `(source, waypoint)` pair does not increase the count. Clearing an
active mismatch requires three positive records with the same source and
waypoint diversity, so one visual false positive cannot reset it.

### Full run: `debug-ep312-0728-122242`

| Step | Source | Waypoint | Visibility | Count | Sources | Locations | Trigger |
|---:|---|---:|---|---:|---:|---:|---:|
| 93 | vision frame | 1 | not observed | 1 | 1 | 1 | no |
| 105 | language panorama | 2 | not observed | 2 | 2 | 2 | no |
| 106 | vision frame | 2 | not observed | 3 | 2 | 2 | yes |
| 107 | language panorama | 3 | not observed | 4 | 2 | 3 | already active |
| 108 | vision frame | 3 | not observed | 5 | 2 | 3 | already active |

The detector emitted exactly one `landmark_not_observed` event. The episode
completed with `success=1`, `distance_to_goal=1.00 m`, `path_length=11.97 m`,
`SPL=0.561`, and `nDTW=0.796`. Navigation success is independent of detector
correctness because this version still records evidence without changing the
policy.

Verification after fusion:

- 15 unit tests passed.
- Single-source evidence cannot trigger.
- Duplicate evidence cannot increase the count.
- One positive false report cannot clear a detected mismatch.
- Positive cross-source, cross-waypoint quorum can clear current detection.
- `py_compile` and `git diff --check` passed.

## False-positive identity inference

Run `debug-ep312-0728-143001` completed without activating the detector.
After the stage gate opened, LA and VA interpreted dark armchairs as a red
sofa by assuming the room's blue lighting changed their apparent color. Three
positive observations accumulated even though the injected landmark was
absent.

The LA and VA observation contracts now require a directly visible identity
and matching visual attributes. They explicitly forbid inferring `observed`
from expected location, similar furniture, or a hypothetical lighting/color
transformation. This run is retained as a negative validation case and must
not be used as a canonical replay source.
