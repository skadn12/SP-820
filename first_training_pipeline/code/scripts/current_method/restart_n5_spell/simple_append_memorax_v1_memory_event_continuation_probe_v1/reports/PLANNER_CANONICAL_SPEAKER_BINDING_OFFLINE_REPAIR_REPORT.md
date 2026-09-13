# Planner Canonical Speaker Binding Offline Repair

## Diagnosis

Fresh R1 v3 reached the Realizer with a structurally valid Planner result, but
the Planner used `the user` in `required_transition`, `after_state`, and
`interaction_beats` while declaring only `SP02` (`Co-workers B`) as the action
speaker. The local Realizer allowlist then correctly rejected turns where the
Realizer inferred `Co-workers A` from the unbound label. This is a Planner
subject-binding failure, not a Memorax write failure and not a global speaker
count requirement.

## Repair

Strict Memory-only Planner materialization now rejects the small set of
unbound role labels `user`, `the user`, and `用户` in action-bearing fields.
The check covers goal, transition, before/after state, required transition,
interaction beats, and actor binding text. Canonical `speaker_refs` and
`actor_ref` remain the source of identity; single-speaker scenes remain legal.

The strict Planner prompt now states that action-bearing free text must use the
exact canonical Parent name implied by the reference and must never use an
unbound role label. No Planner, Gate, Realizer, Memory, turn-budget, or retry
policy was otherwise changed.

## Zero-API verification

- Memory-event continuation tests: **95 passed**.
- Realizer adherence tests: **8 passed**.
- `compileall`: passed.
- `git diff --check`: passed.
- Live R1 v3 Planner response replay: rejected before Realizer with exactly
  three item-scoped errors:

  - `selected_continuations_1_unbound_speaker_alias:the user`
  - `new_development_candidates_1_unbound_speaker_alias:the user`
  - `new_development_candidates_2_unbound_speaker_alias:the user`

- Runner preflight: passed with `api_calls=0` and no QA, Solver, Expansion, or
  Memorax calls.

## Next live boundary

This repair is ready for one new bounded R1 only after a fresh namespace and
fresh run root are selected. The historical v1/v2/v3 runs remain read-only;
none was resumed or overwritten by this offline repair.
