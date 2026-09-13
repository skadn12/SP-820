# Failed Scene Recovery Integration

## Scope

This change wires the existing failed-scene continuation helper into the main
workflow. Planner, Semantic Gate, candidate isolation, the initial Round
Realizer, and promotion rules are unchanged.

## Runtime Flow

```text
Round Realizer (once)
-> whole-round Adherence (once)
-> select only participant-safe partial scenes
-> continuation Realizer (at most once)
-> merge only those scenes
-> Adherence re-audit (once)
-> existing promotion
-> Child Add
```

Scenes that already pass are frozen. A participant-binding failure is not
eligible for append-only continuation and remains quarantined. A scene with
correct participants but incomplete development or durable outcome is eligible.

## Request Roles and Budgets

The continuation Realizer and re-audit use separate logical roles so the
existing one-request-per-role rule does not classify the second calls as
retries:

```text
simple_append_scene_continuation_realizer_v1
memory_event_realizer_adherence_reaudit_v1
```

The runtime hard LLM request limit is `10`; the fast path with the Planner
pre-Gate skipped reserves six LLM calls (Planner, outline audit, initial
Realizer, initial Adherence, continuation Realizer, re-audit). No retry is
introduced.

## Verification

The zero-API fixture covers:

```text
one partial scene -> one continuation call -> one re-audit
passing scenes unchanged
only the eligible scene receives appended turns
final promotion consumes the re-audit result
```

The branch test suite passed after integration, including `166` tests across
the seven package test modules. `compileall`, the live zero-API preflight, and
`git diff --check` passed. No live API, Memorax write, QA, Solver, or training
run was executed.
