# Targeted Planner Repair v1

## Change

The Expansion route now permits one bounded, targeted Planner repair when the
Semantic Gate leaves fewer than three passing candidates.

The repair targets are generated locally in recommendation order:

1. A retryable rejected continuation gets one `retry_same_memory_event`
   target.
2. A retryable rejected new-development candidate gets one
   `replace_new_development` target.
3. Non-retryable or ambiguous event lines are not retried; missing slots become
   `new_development_slot` targets.

The repair request must return exactly one replacement candidate per target.
For a retryable target, the same request also includes an ordered fallback
new-development target. There is no second repair request. Replacement
candidates are appended after
the original pool and are evaluated by the unchanged Semantic Gate.

Initial Gate-pass candidates are frozen. A repair cannot revoke or displace
them. If the later pairwise outline audit cannot form a legal set while keeping
those frozen candidates, the round stops instead of silently replacing them.
If the repair and its same-call fallback still leave fewer than three passing
candidates, the round stops before Realizer; no automatic retry is performed.

## Verification

- Expansion continuation tests: `138/138` passed.
- Shared Memorax simple-append tests: `39/39` passed.
- Route integrity preflight: passed, API calls `0`.
- `compileall`: passed.
- `git diff --check`: passed for the changed Expansion files.
- Full repository tests: `1915` run, `1` failure and `1` skipped. The failure
  is the pre-existing Structural v19.2 Writer-budget preflight, which expects
  a different dirty-worktree state; it is unrelated to this Expansion repair.

## API Safety

No live API, Memorax, Planner, Realizer, QA, Solver, or training call was made
by this change.
