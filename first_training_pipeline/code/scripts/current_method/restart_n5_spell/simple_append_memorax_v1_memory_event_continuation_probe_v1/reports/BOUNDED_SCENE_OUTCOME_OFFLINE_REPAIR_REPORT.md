# Bounded Scene Outcome Offline Repair

## Scope

This zero-API change addresses the `episode-91716` failure in which all three
planned developments were realized but all three durable outcomes remained
partial. The failure was caused by Planner end states that described a later
or broader result than one scene actually completed.

The change does not modify Memorax discovery, candidate selection, Semantic
Gate decisions, Realizer behavior, Adherence Auditor behavior, promotion,
turn budgets, or the permission to introduce new people and new events.

## Contract

The existing State Transition fields remain unchanged:

```text
before_state -> required_transition -> after_state
```

The local program still derives:

```text
new_development = required_transition
durable_outcome = after_state
```

Planner now receives an explicit bounded-outcome rule:

- `required_transition` must happen inside the current scene;
- `after_state` is the smallest stable result already true by scene end;
- a future storyline must not become the current durable outcome;
- introducing a new person or event remains legal when the scene completes a
  concrete introduction, connection, agreement, schedule, action, or result.

A narrow deterministic guard rejects an `after_state` that is explicitly only
future intention, such as `will eventually complete ...`. It does not attempt
semantic classification. A current completed arrangement such as `A and B
agree to walk together on Saturday` remains valid.

## Prompt Versions

The Memory-only strict Planner prompt is now:

```text
memory_context_fusion_planner_prompt_v2_bounded_scene_outcome_person_bucket_only
```

No Realizer, Semantic Gate, or Adherence Auditor prompt version changed.

## Verification

```text
targeted Planner/contract tests: 107 passed
all branch tests:                122 passed
compileall:                      passed
git diff --check:                passed
hard preflight:                  passed
API calls:                       0
```

Added coverage includes:

- explicit future-only `after_state` is rejected before Gate;
- a present agreement containing a future date remains legal;
- Planner prompt contains the bounded scene outcome definition and contrastive
  examples;
- existing new-person, new-event, quota, candidate isolation, Gate, Realizer,
  promotion, and Adherence Auditor tests remain passing.

## Next Boundary

This repair reduces over-scoped planning but does not claim that Prompt wording
can guarantee semantic adherence. The existing post-Realizer Adherence Auditor
remains the final hard check. A bounded scene-repair call is not wired into the
live runtime in this change; it should be evaluated separately after one fresh
R1 confirms whether bounded Planner outcomes reduce partial outcomes.

