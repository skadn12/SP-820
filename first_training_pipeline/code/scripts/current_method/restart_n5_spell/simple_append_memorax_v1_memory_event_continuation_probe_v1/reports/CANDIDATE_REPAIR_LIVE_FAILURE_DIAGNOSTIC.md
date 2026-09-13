# Candidate Repair Live Failure Diagnostic

## Run

`conversation_chronicles_episode_91716_memory_only_candidate_repair_expansion_live_1`

The run root and its Memorax namespace are preserved. It was not resumed or
overwritten.

## Result

```text
failure_stage = planner_continuation
Planner calls = 1
Planner repair calls = 0
Semantic Gate calls = 0
Realizer calls = 0
Child Add calls = 0
QA / Solver / R2 / R3 = 0
```

The Parent Add completed and its bucket visibility was verified. The failure
occurred before the candidate-repair path could be reached.

## Root Cause

The pre-generation overview contained:

```text
person buckets: only broad [事件 @recent] roll-ups
event buckets: 4 concrete event keys
```

The old Memory-only route selected person-bucket event facts exclusively. Its
local rule intentionally skipped a broad `recent` roll-up, so the materialized
candidate pool was empty:

```text
memory/event_candidates.json: candidates = []
event_verifier/materialized_tracks.json: verified_tracks = []
```

The Planner nevertheless returned a continuation for `VT01`. The deterministic
contract correctly rejected this as:

```text
continuation_1_unknown_verified_track
continuation_1_unknown_memory_event
continuation_1_empty_before_state
```

This is a discovery-input mismatch, not a candidate-repair or Gate failure.
The workflow also lacked a local empty-menu guard: it allowed Planner to run
with no legal Memory event reference, so the model hallucinated `VT01`.

## Offline Fix

When Memory-only person-bucket extraction produces no concrete candidates, the
program now falls back to concrete event-bucket keys. Event bucket contents are
kept as non-authoritative hints; no speaker is inferred from Memorax transport
labels. Broad person `[事件 @recent]` roll-ups remain non-selectable during the
fallback. The Planner prompt records the fallback source explicitly.

`event_bucket_only=true` now also selects event-bucket candidates directly.

Before Planner, the workflow now emits `memory/event_discovery_validation` and
stops with `failure_stage=memory_event_discovery` when no concrete candidates
or tracks exist. This keeps an empty Memory menu from becoming a model-created
event reference.

The failed live run remains unchanged. No new live run was started after this
diagnostic fix.

## Verification

```text
branch tests: 127 passed
compileall: passed
git diff --check: passed
API calls during offline fix: 0
```
