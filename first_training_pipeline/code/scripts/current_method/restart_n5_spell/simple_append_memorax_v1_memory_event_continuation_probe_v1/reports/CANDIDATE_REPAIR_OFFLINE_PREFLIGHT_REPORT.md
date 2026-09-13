# Candidate Repair Offline Preflight

## Scope

This change adds one bounded Planner candidate-repair stage to the existing
Memory-only expansion route. It does not change Memorax discovery, the
Semantic Gate rules, candidate selection order, candidate isolation, Realizer
contracts, or Memory write behavior.

The repair path is entered only when the first Gate response is contract-valid
but has fewer than three passing candidates. The repair Planner receives the
rejected candidate reasons and emits exactly the number of replacement
candidates still needed. The unchanged Gate then evaluates the merged pool.

## Deterministic Behavior

```text
initial Planner
  -> Gate #1
  -> if pass_count < 3: one planner repair call
  -> Gate #2 on merged candidates
  -> Realizer only when at least 3 candidates pass
```

Rejected candidates are not edited or silently converted. The repair output is
validated independently, merged by the program, and recompiled. Existing
callers that do not provide a repair callback keep the previous fail-fast
behavior.

## Request Budget

The live role is `simple_append_planner_candidate_repair_v1`. Its per-role
budget is one request. The Semantic Gate has a two-request budget because the
same unchanged Gate contract may run once before repair and once after repair.
The maximum LLM request count is therefore six:

```text
Planner 1 + Planner repair 1 + Gate 2 + Realizer 1 + Adherence Auditor 1
```

Memorax Add/Search requests are tracked separately. No retry is enabled.

## Validation

- Candidate repair prompt requests only the missing number of candidates.
- Repair schema requires exact list length and the existing new-development
  candidate contract.
- Merged candidates are validated with the existing contract, with a bounded
  maximum of six raw new candidates.
- The Gate remains the only authority for duplicate-with-Parent decisions.
- Realizer receives only candidates selected by the second Gate.

## Zero-API Results

```text
targeted continuation tests: 110 passed
adherence/promotion tests:   15 passed
branch total:                125 passed
compileall:                  passed
git diff --check:            passed
live preflight:              passed
API calls during this step:  0
```

The earlier failed live run remains read-only and was not resumed or reused.
No new live run was started in this offline repair step.

## Next Safe Action

After review, a new run root and new Memory namespace may be frozen for one
bounded recovery. The previous failed namespace must not be reused because its
Parent Add is already present.
