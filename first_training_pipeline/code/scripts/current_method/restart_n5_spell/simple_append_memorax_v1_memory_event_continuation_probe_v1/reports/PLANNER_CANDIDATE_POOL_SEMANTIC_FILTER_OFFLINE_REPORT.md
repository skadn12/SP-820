# Planner Candidate-Pool Semantic Filter Offline Report

## Scope

This change is limited to the existing
`simple_append_memorax_v1_memory_event_continuation_probe_v1` branch. It does
not call Planner, Realizer, Semantic Gate, or Memorax.

## Changes

The outline auditor previously received only the first three compiled scenes.
It now receives the complete ranked `candidate_pool`, including fallback new
developments. The local compiler adds deterministic candidate refs such as
`ME05:C01` and includes the Memory event key, display name, contents, and
supporting sources for continuation candidates. No Parent transcript or turn
evidence is added.

The Auditor still returns only pair classifications (`distinct`, `duplicate`,
or `uncertain`). The program keeps the earlier ranked candidate and filters a
later candidate for every duplicate or uncertain pair. The first three remaining
Gate-approved candidates are materialized for the Realizer. No candidate is
rewritten and no rejected candidate is copied into the Realizer input.

## R2 Shadow Replay

The historical R2 compiled plan contains four candidates:

```text
ME05:C01, ND01:C01, ND02:C01, ND03:C01
```

The historical Auditor response contains only three pair reviews because the
old prompt exposed three scenes. Under the new contract it is therefore
correctly classified as incomplete (`P04`–`P06` missing), not as a successful
replay. A deterministic shadow classification marking `ME05:C01` and
`ND02:C01` as the same walk yields:

```text
blocked:   ND02:C01
selected:  ME05:C01, ND01:C01, ND03:C01
isolation: valid
leaked rejected content: 0
```

This is a shadow result only; the historical R2 run was not modified.

## Verification

```text
targeted branch tests:       127 passed
related branch tests:        161 passed
simple_append regression:     39 passed
compileall:                    passed
git diff --check:              passed
live preflight:                pass, API calls = 0
```

The preflight used a temporary run root and the frozen episode-91716 R2 input.
No new live run was created and no historical run was changed.

## Next Gate

The branch is ready for one bounded live recovery only after selecting and
freezing a new run root/namespace. The live Auditor must return all pair refs
for the full candidate pool; a transport, parse, or incomplete-contract result
must stop that run without retry.
