# Scene Replacement Fallback v1

## Purpose

After the existing one-time failed-scene continuation and re-audit, a scene
that still fails must not trigger an unbounded retry loop. This fallback can
replace at most one failed scene with an unused candidate that already passed
the Semantic Gate.

## Contract

1. Passing scenes remain frozen.
2. A failed scene is never retried under the same event.
3. The replacement candidate must be Gate-approved, unused, and from a
   different event/development identity than the selected scenes.
4. Candidate order is the existing Planner/Gate order; no new ranking model is
   introduced.
5. Only one replacement Realizer call is allowed.
6. The replacement receives one final Adherence Auditor call.
7. A failed replacement is quarantined and is not retried again.
8. Child Add still receives only scenes that pass the final promotion audit.

## Data flow

```text
initial Realizer
  -> Adherence
  -> one continuation for eligible incomplete scene
  -> re-audit
  -> if still failed: choose first unused Gate-pass candidate
  -> one replacement Realizer
  -> replacement Adherence
  -> promotion
```

The replacement scene replaces the failed slot completely. Rejected or failed
scene turns are not appended to the replacement, and no rejected candidate
content enters the replacement prompt.

## Budget

The live preflight now reserves:

```text
round Realizer                 1
failed-scene continuation      1
replacement Realizer           1
initial Adherence Auditor      1
continuation re-audit          1
replacement Adherence Auditor  1
```

The runtime hard LLM limit is `12`; all role budgets remain bounded and retries
remain `0`. No Planner, Gate, Memorax, QA, Solver, R2/R3, or training behavior
was changed by this fallback.

## Zero-API verification

- New replacement module tests: `4 passed`.
- Existing expansion contract tests: `139 passed`.
- Continuation + promotion tests: `16 passed`.
- `compileall`: passed.
- `git diff --check`: passed.
- No API, Memorax, Planner, Realizer, QA, or Solver calls were made while
  implementing or testing this change.

The previous `episode-41409` run remains unchanged and is not re-run. Its
partial promotion is historical evidence of the missing fallback, not a new
success result.
