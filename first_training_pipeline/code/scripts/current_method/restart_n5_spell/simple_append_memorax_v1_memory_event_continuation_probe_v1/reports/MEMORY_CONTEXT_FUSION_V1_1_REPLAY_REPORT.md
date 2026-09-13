# Memory Context Fusion v1.1 Replay

Zero-API deterministic replay of the five Memory-only Fast pilot roots.
Historical run artifacts were read-only; no Memorax or model calls were made.

## Summary

- API calls: `0`
- Verifier calls: `0`
- Event candidates: `30` → `26`
- Person-event candidates: `6` → `2`
- Named person event facts bound: `32`
- Duplicate selectable event keys after fusion: `0`
- Audit-only duplicate-looking event-key pairs: `2`
- Related people materialized: `48`
- Relationship facts materialized: `35`
- Supporting sources preserved into packets: `5/5`
- Planner packet fields present: `5/5`
- Participant permission violations: `0`
- 41625 old successful Planner valid after fusion: `False`

## Per Episode

| Episode | Before | After | Standalone person events | Related people | Relationships | Exact dup | Looks similar | Event keys preserved | Packet |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `12596` | 4 | 3 | 1 → 0 | 2 | 2 | 0 | 0 | True | True |
| `178392` | 6 | 5 | 1 → 0 | 10 | 10 | 0 | 0 | True | True |
| `216742` | 5 | 4 | 1 → 0 | 8 | 4 | 0 | 0 | True | True |
| `41409` | 8 | 8 | 0 → 0 | 18 | 9 | 0 | 1 | True | True |
| `41625` | 7 | 6 | 3 → 2 | 10 | 10 | 0 | 1 | True | True |

## Interpretation

Event bucket keys remain the preferred selectable identities. Person bucket recent-event facts are lexically bound to matching event keys and retained with their named person. A concrete person event without an event-bucket match becomes a bounded person-event candidate, so it is not silently discarded. This is deterministic binding, not semantic thread clustering.

Person identity, relationship, preference, and trait facts are attached only when the event content/key conservatively names that person. Related people do not become speakers: the Parent-derived speaker list remains authoritative.

Memory packets explicitly carry `state_authority=memorax_unverified`; the fusion does not create a latest-state claim or negative fact from Memory absence.
