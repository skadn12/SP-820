# Memory-only Gate Preflight

Date: 2026-08-17

## Scope

This preflight changes only the `memory_only_fast` Semantic Gate input. The
historical non-fast path still exposes its existing Parent evidence context.
Planner, Realizer, candidate selection, Adherence Auditor, Memorax, and the
turn contract are otherwise unchanged.

## Input Contract

In `memory_only_fast` mode:

```text
Gate input = Memory event + planner_verified_current_state + candidates
Gate input != complete Parent transcript
```

The post-Realizer Adherence Auditor continues to receive only the materialized
plan and the generated Child dialogue.

## Shadow Replay

The R4 planner artifacts were replayed locally with the 192-turn R3 Parent.
No API was called.

```text
Parent turns                         192
Gate scenes                          4
Parent evidence rows per scene      0, 0, 0, 0
Gate context JSON                    8,852 chars
Approximate context tokens           2,213
Historical R4 Gate prompt            ~39,409 tokens
```

The reduction is caused by removing repeated Parent transcript windows, not
by deleting candidates or changing the scene quota.

## Compatibility

The legacy Gate contract remains available by leaving `memory_only_fast=False`.
Fast-mode validation does not require Parent evidence references because the
Gate no longer receives Parent turns. Candidate coverage and first-PASS
selection remain unchanged.

## Verification

```text
Targeted continuation tests       117 passed
All branch regression tests       142 passed
compileall                         passed
git diff --check                   passed
API calls                          0
Memorax calls                      0
Planner/Realizer calls             0
```

## Status

The compact Gate contract is ready for one fresh bounded R4 canary. The failed
`r4_live_1` run was not resumed or overwritten.
