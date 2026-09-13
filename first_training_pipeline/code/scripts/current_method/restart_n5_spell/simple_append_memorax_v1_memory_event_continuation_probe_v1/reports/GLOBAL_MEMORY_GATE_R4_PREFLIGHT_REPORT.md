# Global Memory Candidate Check Preflight

This corrects the previous implementation direction. There is no local
completed-outcome database. The view is compiled directly from the current
Memorax pre-generation Bucket Search response for the same namespace.

## Data flow

```text
Memorax Pre Search
-> deterministic Global Memory State View
-> Planner candidate pool
-> one Semantic Gate call sees the global view + every candidate
-> selected PASS candidates only
-> Realizer
```

The Gate receives no Parent transcript text. The State View is rebuilt for
each round and is not persisted back to Memorax.

## R4 zero-API replay

```text
person buckets:   5
event buckets:    4
location buckets: 1
item buckets:     1
dreaming buckets: 0

candidates checked: 4
Parent transcript text in Gate context: false
Gate prompt tokens: 7544
Gate completion budget: 2048
context limit: 40960
remaining margin: 31368
API calls: 0
```

All contents from those current Memory buckets are retained in the view. The
Gate prompt explicitly requires comparison against every bucket, while still
distinguishing plans/intentions from completed decisions/actions/results.

## Boundary

This preflight proves the global Memory context is present, fits the request
budget, and does not reintroduce Parent text. It does not prove the model will
make correct semantic decisions; that requires one bounded Gate/live probe.
