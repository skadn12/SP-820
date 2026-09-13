# Gate / Realizer Contract Offline Diagnostic

Date: 2026-08-11

This is a zero-API diagnosis of the three read-only runs in
`memory_event_continuation_robustness_v1_batch_1`.

## Gate: episode 178392

- The request completed normally with `finish_reason=stop`.
- JSON parsing succeeded.
- All six candidate reviews were PASS decisions with
  `duplicate_with_parent=false` and empty Parent evidence.
- All six reviews omitted `reason`.
- The prompt showed a PASS `reason`, but the reason carried no decision-bearing
  information and was identical boilerplate for a clean PASS.
- Diagnosis: conditional output-contract failure, not a semantic reject.

Repair: PASS may omit `reason`; the deterministic validator supplies
`No duplicate Parent development was identified.` REJECT still requires a
nonempty reason and Parent evidence. The Gate decision standard is unchanged.

## Realizer: episode 12596

- The materialized input contained three isolated scene plans.
- The response completed normally with `finish_reason=stop` after 318 completion
  tokens; this was not truncation.
- The raw response contained exactly one scene with nine turns.
- The parser correctly reported `realizer_scene_count`.
- The prompt referred to three plans, but its JSON example contained one scene
  object and it did not state an explicit `len(scenes) == 3` postcondition.
- Diagnosis: model output-contract noncompliance encouraged by an ambiguous
  one-scene shape example; not an input-materialization or parser failure.

## Realizer: episode 216742

- The materialized input contained three isolated scene plans.
- The response completed normally with `finish_reason=stop` after 916 provider
  completion tokens; this was not truncation.
- The raw scene turn counts were exactly `[9, 8, 8]`.
- No turns were dropped by normalization; the parser correctly reported the
  second and third scene turn-budget failures.
- The prompt stated the hard `9-48` range but omitted the intended `14-18` soft
  target, leaving no safety margin above the hard minimum.
- Diagnosis: model length-contract noncompliance, not a parser count error.

## Minimal repair

1. Use a discriminated Gate contract: PASS has no semantic reason requirement;
   REJECT still requires reason and exact Parent evidence.
2. Require exactly three Realizer scene objects in the same input order.
3. Restore the `14-18` per-scene target while retaining the existing hard
   `9-48` range.
4. Show three scene objects in the output shape and require a silent count check.

No Memorax discovery, Planner semantics, Gate decision rule, candidate
selection/isolation, Realizer parser, hard length boundary, or historical run
was changed. No API request was made.

## Verification

- Targeted module tests: `18 passed`.
- Package-aware `restart_n5_spell` tests: `244 passed`.
- Historical Gate shadow replay: valid, Realizer allowed, six PASS reasons
  deterministically supplied.
- Historical Realizer shadow replay: failures remain exactly
  `realizer_scene_count` for episode 12596 and `R01:S02/S03:turn_budget` for
  episode 216742.
- `compileall`: passed.
- `git diff --check`: passed.
- Zero-API preflight: passed with `api_calls=0`; no run root was created.
