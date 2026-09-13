# Outline Candidate Pool R2 Live 1 Failure Diagnostic

## Scope

- Failed run (read-only):
  `/root/autodl-tmp/gxy-selfplay/restart-n5-runs/conversation_chronicles_episode_91716_memory_only_outline_candidate_pool_r2_live_1`
- No run was resumed or overwritten.
- No API was called during diagnosis, repair, replay, or preflight.
- No Child was generated or written by the failed run.

## Failure

The live run stopped at `planner_continuation` after one Memorax Search and one
Planner call. The only Planner validation error was:

```text
new_development_candidate_1_future_only_after_state
```

The rejected text was:

```text
Elena feels more connected to her neighbors and has a plan to improve her yard
with their guidance.
```

This is not a future-only outcome. `feels more connected` and `has a plan` are
current stable states. The old lexical rule saw the later phrase `plan to` and
incorrectly rejected the whole candidate.

## Repair

Two local mechanical changes were made:

1. `feels` and `has/have a plan` are recognized as current-state outcome
   signals when they occur before a future phrase.
2. A bad unused fallback candidate no longer invalidates the whole Planner
   response when later valid ranked candidates already fill the fixed
   three-scene quota. It remains rejected if the quota cannot be filled.

No Planner semantic task, prompt goal, scene quota, Gate standard, Realizer,
Memory behavior, or retry policy was relaxed.

## Exact Offline Replay

The saved `planner/speaker_materialization.json` was replayed against the saved
Memory candidates, verified tracks, and authoritative R2 input.

```text
planner_valid                    = true
errors                           = []
valid_new_candidate_indices      = [1, 2, 3]
selected_new_candidate_indices   = [1, 2]
final_materialized_scene_count   = 3
candidate_refs                   = [ME01:C01, ND01:C01, ND02:C01, ND03:C01]
semantic_pair_count              = 6
```

The fourth candidate remains available as a fallback for the candidate-pool
semantic duplicate filter. No saved live output was edited.

## Verification

```text
targeted contract tests          = 129 passed
all branch tests                 = 163 passed
compileall                       = passed
git diff --check                 = passed
R2 hard preflight                = passed
preflight API calls              = 0
```

The failed live remains a preserved failed run. A subsequent live attempt must
use a new run root; it must not resume this run.
