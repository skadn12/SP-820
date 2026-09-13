# Memory Context Fusion v1.1 Pilot

## What Changed

Memory Context Fusion v1.1 keeps the Memory-only Fast pipeline and adds no new
LLM stage. Memorax event buckets are now the only source of selectable `ME`
candidates. A person-bucket recent event can supplement an exact/key-matched
event, but an unmatched person recent event cannot create a new `ME`.

Person-bucket `[身份]`, `[关系]`, `[偏好]`, and `[性格]` facts are materialized as
`related_people` only when an event key/display/content conservatively names
that person. The packet preserves `supporting_sources` and carries
`state_authority=memorax_unverified`. Related people do not receive speaker
permission; the Parent-derived speaker list remains authoritative.

The frozen Transcript Event Verifier remains disabled. Semantic Gate,
State Transition Contract, Programmatic Scene Quota, Realizer, Child Add, and
retry policy were not changed.

## Five-Root Zero-API Replay

- Event candidates: `30 -> 24`
- Standalone person recent-event candidates: `6 -> 0`
- Duplicate selectable event keys after fusion: `0`
- Audit-only duplicate-looking key pairs: `1` (41409; not auto-merged)
- Related-person entries across packets: `38`
- Relationship facts across packets: `27`
- Supporting sources preserved: `5/5`
- Planner packet fields present: `5/5`
- Participant permission violations: `0`
- Historical successful 41625 Planner output remains valid under fused
  candidates: `true`
- API / Verifier calls: `0 / 0`

The replay report is in `MEMORY_CONTEXT_FUSION_V1_1_REPLAY_REPORT.md` and its
JSON companion.

## Three-Root Fresh Pilot

All roots used fresh run roots and fresh Memorax namespaces. There were no
retries and no Transcript Event Verifier calls.

| Episode | Candidates | Planner | Gate | Realizer | Child Add | Tokens | Failure |
|---|---:|---:|---:|---:|---:|---:|---|
| `61555` | 3 | 1 | 0 | 0 | 0 | 3,774 | Planner participant contract |
| `146700` | 3 | 1 | 0 | 0 | 0 | 3,158 | Planner used noncanonical Memory aliases |
| `34406` | 6 | 1 | 1 | 0 | 0 | 11,964 | ND01 had no Gate-passing candidate |

Aggregate:

- Fresh pipeline success: `0/3`
- Planner contract pass: `1/3`
- Gate reached: `1/3`
- Gate coverage when reached: `3/3`
- Realizer calls: `0`
- Child Add calls: `0`
- Total LLM requests: `4`
- Total LLM tokens: `18,896`
- Retries: `0`

### 61555

The fused packet yielded three event-bucket candidates and related-person
context. Planner selected one continuation, then produced one new scene with a
single participant and one scene using undeclared `user` / `Therapist` names.
The existing participant validator stopped the run before Gate.

### 146700

Planner selected a report-error event but copied translated Memory aliases
`同事A` and `上司` as participants. The authoritative Parent speaker names are
`Co-workers A` and `Co-workers B`. Participant closure stopped the run before
Gate. This exposes a name-canonicalization gap between Memorax display text and
the authoritative speaker registry.

### 34406

Planner passed with two continuations and one controlled-new scene. Gate
returned complete `3/3` coverage: two candidates passed and ND01 was rejected.
Because ND01 had no alternative candidate, the frozen selection policy stopped
before Realizer. The cited Parent turns describe planning a movie night; the
new candidate added Elena to a movie-themed meeting, so the rejection should be
reviewed as a possible Gate boundary error, but the Gate was not modified or
rerun in this experiment.

## Conclusion

The requested Memory fusion is mechanically supported: event identity no
longer comes from person recent-events, person/relationship context reaches the
Planner, sources remain distinguishable, and speaker permission is unchanged.

The complete Fresh R1 pipeline is not yet supported by this pilot (`0/3`). The
remaining failures are downstream and concentrated in two areas:

1. Planner participant canonicalization and minimum-speaker compliance.
2. Gate treatment of new developments that share a planned story setting but
   add a different participant or transition.

No code was changed after the first live request, no run was retried, and no
Realizer, Child Add, QA, Solver, R2/R3, or training stage was run.
