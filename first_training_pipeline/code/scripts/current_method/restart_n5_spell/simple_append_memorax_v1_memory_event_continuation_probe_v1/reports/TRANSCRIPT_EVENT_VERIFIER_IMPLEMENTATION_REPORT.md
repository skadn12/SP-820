# Transcript Event Verifier Implementation Report

## Scope

This change separates authoritative Parent-state verification from Planner
continuation planning. Memorax remains a recall/discovery layer and the Parent
transcript remains authoritative.

## New flow

```text
Memorax event candidates
  -> one Transcript Event Verifier call
  -> verified tracks (state + 1-4 evidence positions)
  -> deterministic Parent turn-ref materialization
  -> Planner selects verified_track_ref and plans only the next transition
  -> existing Semantic Gate
  -> existing candidate selection/isolation
  -> existing Realizer
```

The verifier emits only `memory_event_ref`, `verified_current_state`, and
`evidence_positions`. The program creates `VT##`, canonical Parent turn refs,
and evidence source text. Planner continuation items no longer accept
`evidence_turn_refs` or `before_state`; both are frozen from the verified track.
Legacy fields are rejected by the Planner contract.

## Request policy

The verifier is one explicit outbound role with a per-role budget of one and no
retry. The four LLM roles are:

```text
transcript_event_verifier_v1
simple_append_planner_v1
memory_event_realization_aware_semantic_gate_v1
simple_append_round_realizer_v1
```

The total LLM request budget is four. Memorax, Gate semantics, Realizer,
candidate isolation, and scene quota behavior are otherwise unchanged.

## Verification

```text
targeted branch tests: 71 passed
compileall: passed
git diff --check: passed
hard preflight: passed, API calls = 0
```

Hard preflight confirms the four-role allowlist coverage, complete 66-turn /
5-session Parent inclusion, preserved Parent tail, unchanged input/config
bindings, and zero QA/Solver/Expansion calls.

No live R1 was run by this implementation step.
