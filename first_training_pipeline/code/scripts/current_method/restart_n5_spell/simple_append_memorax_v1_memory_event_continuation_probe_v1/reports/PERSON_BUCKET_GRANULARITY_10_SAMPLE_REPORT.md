# Memorax Person-Bucket Granularity: 10-Sample Report

## Scope

This report combines the first five-sample pilot and the corrected second five-sample pilot. Each episode used a distinct Memorax namespace and ran only Parent Add plus bucket Search. No Planner, Realizer, QA, or Solver was called.

The first pilot's runner later reported a local regex error after Add/Search; its raw snapshots remain valid. The second pilot used a corrected all-bucket query contract and completed all five runs.

## Per-Episode Audit

| Episode | Event rows by person | Classification | Audit note |
|---|---:|---|---|
| 12596 | 1 + 1 | broad rollup | One row per person merges finances, gardening, sunrise, and gap-year discussion. |
| 178392 | 7 + 7 | granular | Ham, job change, movies, beach, and support are mostly separate rows. |
| 216742 | 1 + 1 | sparse / incomplete | The window-ticket event is present, but author publication and other Parent material are omitted from event rows. |
| 34406 | 5 + 5 | mostly granular | Party, debt, driving/friend conflict, progress, and hobbies are separated; a few related facts remain merged. |
| 41625 | 5 + 4 | mostly granular | Climate, anger/apology, music career, charity, and festival planning are largely separated. |
| 13836 | 1 + 1 | broad rollup | Restaurant/yoga/boutique, move, motorcycle, and apology/conflict are packed into one row per person. |
| 41409 | 4 + 4 | granular | Homework, project help, apology/listening, and funeral are separate rows; the same rows are duplicated for both people. |
| 61555 | 2 + 1 + 1 | mixed / identity contamination | A `dad` person bucket appears; chair/clothing/support are merged and event attribution is not cleanly aligned with the canonical speakers. |
| 91716 | 4 + 3 | granular with some merging | Shed, hike, breakup, stranger mistake, trail plan, weeds, and recalled events are mostly separate. |
| 146700 | 5 + 4 | granular | Soccer, apology, flu/return, health coverage, and report mistake are independently listed. |

## Distribution

Using the conservative manual labels above:

```text
granular or mostly granular: 6 / 10 = 60%
broad rollup:                2 / 10 = 20%
sparse / incomplete:         1 / 10 = 10%
mixed / identity contamination: 1 / 10 = 10%
```

If “mostly granular” is counted as usable for Planner background, the usable-looking share is 6/10. If the requirement is “every event row is atomic, correctly attributed, and coverage-complete,” the rate is lower because 34406, 41625, 41409, and 91716 still contain some merged or duplicated facts.

## What This Means

The person bucket is **more often multi-event than single-rollup** in this 10-sample set, but it is not a stable event ledger:

```text
person bucket = character-centered story overview
event row     = useful candidate clue, not guaranteed event identity
```

Three distinct failure modes are visible:

1. **Broad merge:** 12596 and 13836 combine several unrelated developments in one `[事件]` row.
2. **Coverage loss:** 216742 keeps only one event row even though the Parent contains other developments.
3. **Attribution/merge noise:** 61555 introduces a `dad` bucket and mixes multiple developments across person rows.

There is also duplication without loss of granularity: 41409 lists the same four event rows under both people. That is a deduplication/attribution issue, not evidence that the rows are atomic for selection.

## Raw Paths

First pilot:

```text
/root/autodl-tmp/gxy-selfplay/restart-n5-runs/
conversation_chronicles_episode_<episode>_person_bucket_granularity_pilot_v1/
memory/person_bucket_snapshot.json
```

Second pilot:

```text
/root/autodl-tmp/gxy-selfplay/restart-n5-runs/
conversation_chronicles_episode_<episode>_person_bucket_granularity_pilot_v2b/
memory/person_bucket_snapshot.json
```

The five v2b runs used 76 Memorax HTTP calls in total, including asynchronous status polling. There were no Planner, Realizer, QA, or Solver calls and no Add retry.

## Conclusion

Across 10 samples, Memorax person buckets lean toward **moderately fine-grained character summaries**, not consistently atomic event records. They can be supplied to Planner as background and candidate discovery material, but selectable scene events still need a conservative local deduplication/attribution step. We should not treat every person `[事件]` row as an independent continuation without that step.
