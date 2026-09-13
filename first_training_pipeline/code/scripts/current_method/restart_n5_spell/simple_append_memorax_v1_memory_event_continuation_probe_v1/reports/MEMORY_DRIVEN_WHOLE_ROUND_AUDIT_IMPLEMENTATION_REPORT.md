# Memory-Driven Whole-Round Audit Implementation Report

## Scope

This branch now implements the expansion-only flow requested for the
Memory-driven fast path:

```text
Memory event discovery
-> Planner
-> Semantic continuation gate
-> one whole-round Realizer call
-> one whole-round Adherence Auditor call
-> Child Add only when every scene passes
```

No QA, Solver, Round 2/3, Training, or new live run was executed in this
implementation pass.

## Write Boundary

The generated Child is provisional after Realizer normalization. It is
assembled and audited, but the `memory/child_add_intent.json` and Child Add
request are created only after the Adherence Auditor returns a valid audit in
which every scene has:

```text
participant_adherence = pass
development_status = realized
durable_outcome_status = realized
```

Any invalid audit or any failed scene raises a workflow error before Child Add.
The rejected Child remains in the run artifacts for diagnosis and is never
written to Memorax by this path.

## Auditor Contract

The Auditor is one LLM request for the entire round. It returns only semantic
statuses and scene-local evidence positions. The program deterministically
maps positions to canonical Child turn references, computes scene verdicts,
and computes the summary. It does not let the model generate scene IDs,
canonical turn IDs, or final PASS/FAIL fields.

## Frozen Request Budget

The live runner records the following maximums:

| Role | Maximum |
| --- | ---: |
| Planner | 1 |
| Semantic continuation gate | 1 |
| Round Realizer | 1 |
| Whole-round Adherence Auditor | 1 |
| Event verifier | 0 in `--memory-only-fast` mode |
| Child Add | 1, only after an all-scene PASS |
| Retry | 0 |
| QA / Solver / R2 / R3 | 0 |

The configured model is `Qwen/Qwen3-14B`; the Auditor completion budget is
`4096` tokens and the live transport timeout is `600` seconds.

## Zero-API Verification

Passed:

```text
memory_event_continuation_probe_v1 tests: 93 passed
realizer_adherence tests: 7 passed
compileall: passed
git diff --check: passed
live --preflight-only: passed, api_calls=0
```

The preflight froze and verified the authoritative Parent, source/config
hashes, complete sessions, Parent tail preservation, outbound Auditor role,
and the request budget. A regression fixture also verifies that a partial
Adherence result stops the workflow with no Child Add request.

## Interpretation

This closes the mechanical expansion-layer gap: Memory drives event selection,
one Realizer call creates the round, one post-generation Auditor reviews the
whole round, and only approved output is eligible for durable Memory write.
It does not claim semantic quality for a new live episode; that requires a
separately authorized Fresh R1. The earlier exploratory QA run is not part of
this expansion result.

## Current Recovery Extension

The baseline description above predates the bounded failed-scene recovery now
wired into the main live runner. When the first Adherence finds a
participant-safe but incomplete scene, the runner may append one continuation
and perform one final Adherence re-audit before promotion. Passing scenes stay
frozen and participant-drift scenes stay quarantined. See
`FAILED_SCENE_RECOVERY_INTEGRATION_REPORT.md` for the current budget and
zero-API verification.
