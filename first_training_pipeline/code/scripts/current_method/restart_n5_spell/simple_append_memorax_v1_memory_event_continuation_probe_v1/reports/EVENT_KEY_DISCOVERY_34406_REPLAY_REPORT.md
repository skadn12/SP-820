# Event-Key Discovery Replay - Episode 34406

## Scope

Zero-API deterministic replay using the frozen pre-generation Memorax overview
from:

`conversation_chronicles_episode_34406_memory_event_continuation_state_transition_contract_v1_live_1`

Frozen replay input SHA-256:
`085ba19007d7feaef238ffa8b06bb910cb799935df4cb140f78b7e47794f1682`

## Before / After

| Metric | Before | After |
|---|---:|---:|
| selectable candidate count | 5 | 1 |
| duplicate event-key candidate count | 2 | 0 |
| `聚会` candidates | 3 | 1 |
| distinct selectable event keys | 3 | 1 |

Before keys:

```text
聚会
聚会
聚会
classmates a:recent_event:01
classmates b:recent_event:01
```

After keys:

```text
聚会
```

## Provenance Result

The single `聚会` candidate retains:

- all three original contents from the Memorax event bucket;
- the event bucket key and display key;
- the Classmates A person-recent source;
- the Classmates B person-recent source.

The two person-recent entries both explicitly mention `party`, so the frozen
mechanical rule records them as supporting sources instead of creating new
selectable identities. They are broad mixed summaries containing debt, driving,
friendship, hobbies, and party material. Splitting those summaries into separate
events would require a later semantic extraction step, which is outside this
event-key-only repair.

## Validation

- Targeted tests: `26/26` passed.
- Related repository tests: `259/259` passed.
- `compileall`: passed.
- `git diff --check`: passed.
- Module hard preflight: passed with `api_calls=0`.
- Live eligibility: failed because distinct selectable candidates = `1 < 3`.

## Decision

```text
event_key_candidate_identity_fixed = true
duplicate_selectable_event_key_count = 0
reasonable_distinct_candidate_count = 1
live_allowed = false
api_calls = 0
```

The confirmed bug was real: three contents of one Memorax event bucket had been
incorrectly flattened into three selectable candidates. That defect is closed.
For episode 34406, the corrected result also shows that Memorax exposes only one
clean event bucket; the person-recent records are non-atomic aggregates rather
than reliable independent event identities. Per the frozen condition, stop
without running Fresh R1 and without adding clustering or prompt patches.
