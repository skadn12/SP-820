# Required Participant Speaker Contract Offline Repair

## Scope

This repair changes speaker handling from a closed allowlist to a required
coverage contract. It does not change Memory discovery, Planner development
selection, Semantic Gate decisions, scene count, turn budgets, promotion, or
API retry policy.

## Contract

- `required_participants` are people who must appear in the realized scene.
- Other stable, non-transport speakers may appear naturally.
- `user` and `assistant` remain forbidden as character names.
- Required-person coverage and speaker identity are deterministic checks.
- Actor ownership, transition realization, and outcome realization remain
  semantic Adherence Auditor checks.
- An auxiliary speaker may support the interaction but cannot take over the
  bound actor's core action.

The materialized plan retains a deterministic `participants` compatibility
alias for frozen downstream consumers. It is derived locally and no longer
means a closed speaker allowlist.

## Updated Paths

- Planner single-event schema and materialization
- Main Round Realizer prompt and normalization
- Realizer Adherence input and prompt
- Failed-scene continuation prompt and materialization
- Failed-scene replacement prompt and materialization
- Targeted fixtures for the main, continuation, and replacement paths

## Offline Replay

Historical run (read-only):

`conversation_chronicles_episode_91716_single_event_line_r1_live_3`

Before this repair, `Neighbors B` produced 21 speaker allowlist errors because
the plan listed only `Neighbors A`. Replaying the saved plan and saved Realizer
output with the repaired structural contract produced:

- structural validity: `true`
- structural errors: `0`
- required participant in every scene: `Neighbors A`
- additional speaker in every scene: `Neighbors B`

This replay does not declare the historical run successful and does not bypass
semantic Adherence. It only confirms that an additional speaker is no longer a
structural error.

## Verification

- Targeted tests: `179/179` passed
- All branch tests: `196/196` passed
- `compileall`: passed
- `git diff --check`: passed
- API calls: `0`
- Historical run writes: `0`

## Bounded Fresh R1 Attempt

A new run was created after preflight at:

`/root/autodl-tmp/gxy-selfplay/restart-n5-runs/conversation_chronicles_episode_91716_required_participant_contract_r1_live_1`

It used a fresh Memorax namespace and was run once without retry. It stopped at
`planner_continuation` before Realizer. The saved Planner response exposed two
mechanical defects in the then-current code:

1. The shared speaker materializer had already resolved `SP02` to `Neighbors B`,
   but workflow converted it back to `SP02`; the ordered validator compared that
   ref against canonical names and rejected the actor.
2. The ordered validator rejected a step when its goal/beat mentioned an
   auxiliary canonical person who was not in the required coverage list.

The run therefore recorded:

- Planner requests: `1`
- Realizer requests: `0`
- Adherence requests: `0`
- Child Add: `0`
- failure stage: `planner_continuation`
- Planner usage: `687` prompt + `538` completion = `1,225` tokens

The run remains untouched and is not considered successful. The two defects
were fixed offline afterward: canonical actor names are preserved through
ordered validation, and auxiliary mentions are no longer a hard participant
allowlist error. The full branch suite still passes `196/196` after these fixes.

Replaying the same saved Planner JSON through the repaired code now gives:

- speaker materialization: valid
- ordered-plan validation: valid
- required coverage: `Neighbors B`, `Neighbors B`, `Neighbors A + Neighbors B`
- API calls during replay: `0`

The saved run is still a failed historical attempt. A future live verification
must use a new run root and a new namespace; it must not resume or overwrite
this run.
