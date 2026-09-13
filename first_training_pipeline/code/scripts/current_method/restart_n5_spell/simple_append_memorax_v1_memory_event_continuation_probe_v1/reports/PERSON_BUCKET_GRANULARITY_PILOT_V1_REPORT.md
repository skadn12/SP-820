# Memorax Person-Bucket Granularity Pilot v1

## Scope

This pilot used five fresh episodes and isolated Memorax namespaces. Each episode ran only:

```text
empty namespace check
-> one Parent Add
-> bounded task polling
-> one person-only bucket search
-> offline audit
```

No Planner, Semantic Gate, Realizer, Child Add, QA, or Solver was called. Add retries were zero.

## Results

| Episode | Person buckets | Event rows by person | Offline classification | Main observation |
|---|---:|---:|---|---|
| 12596 | 2 | 1 + 1 | broad rollup | Each `[event @Recent]` row merges finances, gardening, sunrise, and gap-year discussion. |
| 178392 | 2 | 7 + 7 | granular | Ham, job change, movies, beach trip, and emotional support are mostly separate event rows. |
| 216742 | 2 | 1 + 1 | sparse / incomplete | Only the broken-window ticket is represented as an event. The Parent also contains becoming a published author and other episodes. |
| 34406 | 2 | 5 + 5 | mostly granular | Party, debt, driving/friend conflict, later driving progress, and hobbies are split, with some related facts still merged. |
| 41625 | 2 | 5 + 4 | mostly granular | Climate discussion, anger/apology, music career, charity event, and music-festival planning are largely separated. |

Observed distribution:

```text
clearly or mostly granular: 3 / 5
broad rollup:              1 / 5
sparse / incomplete:       1 / 5
```

The result therefore leans toward fine-grained event rows, but the behavior is not stable enough to treat one person-bucket row as one event unconditionally. Two of five samples require special handling: one merges several events into a single row, while another omits multiple Parent events.

## Important Distinction

Granularity and coverage are separate properties:

```text
12596: coverage exists, but granularity is too broad.
216742: output is compact because coverage is incomplete, not because the Parent has one event.
```

The `[event @tag]` tag also does not determine granularity. Both broad and granular outputs use `@Recent` or equivalent recent-time tags. The actual content and number of independently listed event rows must be inspected.

## Runtime Note

All five Parent Add tasks completed successfully and all five person-bucket snapshots were saved. The pilot runner subsequently recorded `status=failed` because its offline report classifier contained an invalid regular expression:

```text
unbalanced parenthesis at position 36
```

This occurred after Add and Search. It did not cause an API retry and does not invalidate the raw Memorax snapshots. The classifications in this report were recovered offline from those snapshots and the frozen Parent transcripts.

## Raw Artifacts

Each run stores the returned data at:

```text
/root/autodl-tmp/gxy-selfplay/restart-n5-runs/
conversation_chronicles_episode_<episode>_person_bucket_granularity_pilot_v1/
memory/person_bucket_snapshot.json
```

Episodes:

```text
12596
178392
216742
34406
41625
```

## Conclusion

Memorax person buckets more often produced multiple event-level rows in this five-sample pilot, but did not guarantee atomic event granularity or complete event coverage. The safe downstream interpretation is:

```text
person bucket = useful character-centered story overview
person event row != guaranteed atomic event identity
```

It is reasonable to give the full person-bucket overview to the Planner as background. It is not yet reliable to flatten every `[event]` row directly into an independently selectable scene without a lightweight local split/dedup step or Planner-side selection over the overview.
